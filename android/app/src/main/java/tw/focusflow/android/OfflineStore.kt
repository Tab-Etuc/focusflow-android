package tw.focusflow.android

import android.content.Context
import android.net.Uri
import android.os.SystemClock
import android.provider.Settings
import androidx.media3.common.C
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.BaseDataSource
import androidx.media3.datasource.DataSpec
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.io.RandomAccessFile
import java.security.MessageDigest
import java.util.UUID

private const val CHUNK=1024*1024
private const val OVERHEAD=28
private const val CACHE_LIMIT=512L*1024*1024
private const val MAX_META=8L*1024*1024

class OfflineLesson internal constructor(val folder:File,val lease:JSONObject,val elapsed:Long,val boot:Int) {
    val id get()=folder.name
    val course get()=lease.getLong("course_id")
    val video get()=lease.getLong("video_id")
    val size get()=lease.getLong("size")
    val title get()=lease.getString("title")
    val transcript get()=lease.items("transcript")
    val endpoint get()="/courses/$course/videos/$video"
    val expires get()=lease.getLong("expires_at")
}

class OfflineStore(context:Context,private val session:SessionStore,private val owner:Long,private val base:String) {
    private val root=session.offlineRoot
    private val resolver=context.applicationContext.contentResolver
    private val boot=Settings.Global.getInt(resolver,Settings.Global.BOOT_COUNT,-1)
    private fun purpose(id:String,suffix:String)="$base|$owner|$id|$suffix"

    private fun validate(lease:JSONObject) {
        require(lease.getLong("owner_id")==owner)
        require(lease.getLong("course_id")>0 && lease.getLong("video_id")>0)
        require(lease.getLong("size") in 1..524288000L)
        require(lease.getString("digest").matches(Regex("[a-f0-9]{64}")))
        require(lease.getLong("expires_at")-lease.getLong("issued_at") in 1..3600)
    }

    fun valid(lesson:OfflineLesson):Boolean {
        val now=System.currentTimeMillis()/1000
        val age=SystemClock.elapsedRealtime()-lesson.elapsed
        return session.identityValid(owner,base) && lesson.boot>=0 && lesson.boot==boot &&
            age>=0 && age<(lesson.expires-lesson.lease.getLong("issued_at"))*1000 &&
            now>=lesson.lease.getLong("issued_at")-120 && now<lesson.expires
    }

    private fun read(folder:File):OfflineLesson {
        val file=File(folder,"lease")
        require(file.length() in 29..MAX_META)
        val data=JSONObject(session.unseal(purpose(folder.name,"lease"),file.readBytes()).toString(Charsets.UTF_8))
        val lease=data.getJSONObject("lease")
        validate(lease)
        val lesson=OfflineLesson(folder,lease,data.getLong("elapsed"),data.getInt("boot"))
        val encryptedSize=lesson.size+((lesson.size+CHUNK-1)/CHUNK)*OVERHEAD
        require(File(folder,"media").length()==encryptedSize)
        return lesson
    }

    suspend fun entries():List<OfflineLesson> = withContext(Dispatchers.IO) {
        if(!session.identityValid(owner,base)) return@withContext emptyList()
        root.listFiles().orEmpty().filter {it.isDirectory && !it.name.endsWith(".tmp")}.mapNotNull {folder->
            val lesson=runCatching {read(folder)}.getOrNull()
            if(lesson==null || !valid(lesson)) {folder.deleteRecursively();null} else lesson
        }.sortedBy {it.title}
    }

    suspend fun remove(lesson:OfflineLesson)=withContext(Dispatchers.IO) {lesson.folder.deleteRecursively()}

    private fun sameMaterial(a:JSONObject,b:JSONObject):Boolean =
        listOf("owner_id","course_id","video_id","revision","policy_version","attempt","size","digest")
            .all {a.get(it)==b.get(it)}

    suspend fun checkOnline(api:Api,lesson:OfflineLesson) {
        require(api.base==base)
        if(!valid(lesson)) {remove(lesson);throw IOException("離線教材授權已到期，請重新下載")}
        try {
            val current=api.json(lesson.endpoint+"/offline-lease")
            if(!sameMaterial(lesson.lease,current) || current.getLong("expires_at")<lesson.expires) {
                remove(lesson)
                throw ApiException(409,"offline_material_changed")
            }
        } catch(error:ApiException) {
            if(error.status in listOf(401,403,404,409)) remove(lesson)
            throw error
        } catch(error:IOException) {
            // A network failure can use an existing, unexpired local lease.
            if(!valid(lesson)) throw error
        }
    }

    suspend fun download(api:Api,course:Long,video:Long,onProgress:suspend (Float)->Unit) = withContext(Dispatchers.IO) {
        require(api.base==base && session.identityValid(owner,base))
        val elapsed=SystemClock.elapsedRealtime()
        val bootAtStart=boot
        require(bootAtStart>=0) {"裝置無法驗證離線授權"}
        val endpoint="/courses/$course/videos/$video"
        val grant=api.json(endpoint+"/offline-lease?include_transcript=true")
        validate(grant)
        require(grant.getLong("course_id")==course && grant.getLong("video_id")==video && grant.has("transcript"))
        root.mkdirs()
        val existing=entries()
        val replaced=existing.filter {it.course==course && it.video==video}
        val size=grant.getLong("size")
        require(existing.filterNot {it in replaced}.sumOf {it.size}+size<=CACHE_LIMIT &&
            existing.size-replaced.size<8) {"離線教材空間已滿，請先刪除舊教材"}
        require(root.usableSpace>size+128L*1024*1024) {"裝置空間不足"}
        val id=UUID.randomUUID().toString()
        val temp=File(root,"$id.tmp")
        check(temp.mkdir())
        val destination=File(root,id)
        val lesson=OfflineLesson(destination,grant,elapsed,bootAtStart)
        val digest=MessageDigest.getInstance("SHA-256")
        try {
            var downloaded=0L
            File(temp,"media").outputStream().buffered().use {output ->
                api.download(endpoint+"/media",size) {index,bytes ->
                    if(!valid(lesson)) throw IOException("離線教材授權已失效")
                    digest.update(bytes)
                    output.write(session.seal(purpose(id,"chunk:$index"),bytes))
                    downloaded+=bytes.size
                    onProgress(downloaded.toFloat()/size)
                }
            }
            val checksum=digest.digest().joinToString("") {"%02x".format(it.toInt() and 255)}
            if(checksum!=grant.getString("digest")) throw IOException("影片驗證失敗")
            val current=api.json(endpoint+"/offline-lease")
            if(!sameMaterial(grant,current) || !valid(lesson)) throw IOException("教材或授權已異動")
            val meta=obj("lease" to grant,"elapsed" to elapsed,"boot" to bootAtStart)
            val encrypted=session.seal(purpose(id,"lease"),meta.toString().toByteArray(Charsets.UTF_8))
            require(encrypted.size<=MAX_META)
            File(temp,"lease").writeBytes(encrypted)
            check(temp.renameTo(destination))
            replaced.forEach {it.folder.deleteRecursively()}
        } finally {temp.deleteRecursively()}
        lesson
    }

    internal fun decryptChunk(lesson:OfflineLesson,index:Long,file:RandomAccessFile):ByteArray {
        if(!valid(lesson)) throw IOException("Offline lease expired")
        val length=minOf(CHUNK.toLong(),lesson.size-index*CHUNK).toInt()
        require(length>0)
        val encrypted=ByteArray(length+OVERHEAD)
        file.seek(index*(CHUNK+OVERHEAD))
        file.readFully(encrypted)
        return try {session.unseal(purpose(lesson.id,"chunk:$index"),encrypted)}
        catch(error:Exception) {throw IOException("Offline media authentication failed",error)}
    }
}

@androidx.annotation.OptIn(UnstableApi::class)
class OfflineDataSource(private val store:OfflineStore,private val lesson:OfflineLesson):BaseDataSource(false) {
    private var file:RandomAccessFile?=null
    private var uri:Uri?=null
    private var position=0L
    private var remaining=0L
    private var chunkIndex=-1L
    private var chunk=ByteArray(0)
    private var opened=false

    override fun open(dataSpec:DataSpec):Long {
        transferInitializing(dataSpec)
        if(!store.valid(lesson) || dataSpec.position !in 0..lesson.size) throw IOException("Offline media unavailable")
        position=dataSpec.position
        remaining=lesson.size-position
        if(dataSpec.length!=C.LENGTH_UNSET.toLong()) remaining=minOf(remaining,dataSpec.length)
        file=RandomAccessFile(File(lesson.folder,"media"),"r")
        uri=dataSpec.uri
        opened=true
        transferStarted(dataSpec)
        return remaining
    }

    override fun read(buffer:ByteArray,offset:Int,length:Int):Int {
        if(length==0) return 0
        if(!store.valid(lesson)) throw IOException("Offline lease expired")
        if(remaining==0L) return C.RESULT_END_OF_INPUT
        val index=position/CHUNK
        if(index!=chunkIndex) {
            chunk=store.decryptChunk(lesson,index,checkNotNull(file))
            chunkIndex=index
        }
        val start=(position%CHUNK).toInt()
        val count=minOf(length.toLong(),remaining,(chunk.size-start).toLong()).toInt()
        chunk.copyInto(buffer,offset,start,start+count)
        position+=count
        remaining-=count
        bytesTransferred(count)
        return count
    }

    override fun getUri()=uri

    override fun close() {
        try {file?.close()} finally {
            file=null;uri=null;chunk.fill(0);chunk=ByteArray(0);chunkIndex=-1
            if(opened) {opened=false;transferEnded()}
        }
    }
}
