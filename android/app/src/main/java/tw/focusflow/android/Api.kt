package tw.focusflow.android

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URI
import java.net.URLEncoder
import java.util.UUID

fun obj(vararg pairs: Pair<String, Any?>) = JSONObject().apply { pairs.forEach { (key, value) -> put(key, value ?: JSONObject.NULL) } }
fun JSONObject.items(key: String = "items"): List<JSONObject> = optJSONArray(key)?.let { array ->
    List(array.length()) { array.getJSONObject(it) }
} ?: emptyList()
fun JSONObject.string(key: String, fallback: String = ""): String =
    if (isNull(key)) fallback else optString(key, fallback)
fun encode(value: String) = URLEncoder.encode(value, "UTF-8")
fun timestamp(ms: Long): String = "%02d:%02d".format(ms / 60000, ms / 1000 % 60)

class ApiException(val status: Int, val code: String) : IOException(code)

private val errors = mapOf(
    "invalid_credentials" to "帳號、密碼或角色有誤",
    "login_locked" to "登入失敗次數過多，請稍後再試",
    "course_not_found" to "課程不存在或沒有存取權限",
    "daily_limit_reached" to "今日提問額度已用完",
    "youtube_not_configured" to "伺服器尚未設定 YouTube OAuth",
    "youtube_not_playable" to "影片尚未處理完成，請稍後重新審核",
    "course_changed" to "課程內容已異動，請重新整理",
    "duplicate_video" to "課程內已有相同影片",
    "provider_timeout" to "AI 服務逾時，請稍後重試",
    "provider_unavailable" to "AI 服務暫時無法連線",
    "provider_http_error" to "AI 服務回應異常，請稍後重試",
    "provider_rate_limited" to "AI 服務忙碌，請稍後重試",
    "quiz_generation_failed" to "測驗生成內容未通過檢查，請重新產生",
    "conversation_busy" to "此對話仍有回答處理中",
    "email_exists" to "此 Email 已註冊",
    "no_script_evidence" to "目前沒有足夠教材證據"
)
fun Throwable.displayMessage(): String = when (this) {
    is ApiException -> errors[code] ?: when (status) {
        401 -> "登入憑證已失效，請重新登入"
        403 -> "沒有操作權限"
        422 -> "請檢查輸入欄位（$code）"
        429 -> "使用額度或請求次數已達上限"
        else -> "操作失敗（HTTP $status：$code）"
    }
    is IOException -> "連線失敗，請檢查網路及伺服器網址"
    else -> message ?: "操作失敗"
}

fun validateEndpoint(value: String): String {
    val uri = URI(value.trim())
    require(uri.host != null && uri.rawUserInfo == null && uri.rawQuery == null && uri.rawFragment == null) { "請輸入有效伺服器網址" }
    require(uri.scheme == "https" || (BuildConfig.DEBUG && uri.scheme == "http" && uri.host in listOf("10.0.2.2","127.0.0.1","localhost"))) { "正式環境須使用 HTTPS" }
    return value.trim().trimEnd('/')
}

class Api(val base: String, val credential: String? = null) {
    suspend fun json(path: String, method: String = "GET", data: JSONObject? = null): JSONObject =
        withContext(Dispatchers.IO) {
            val bytes = data?.toString()?.toByteArray(Charsets.UTF_8)
            val result = request(path,method,bytes,"application/json")
            if(result.isEmpty()) JSONObject() else JSONObject(result.toString(Charsets.UTF_8))
        }

    suspend fun rows(path: String, cursorKey: String = "after", maxPages: Int = 30): List<JSONObject> {
        val rows = mutableListOf<JSONObject>()
        var cursor: String? = null
        repeat(maxPages) {
            val page = json(path + if (cursor == null) "" else (if ('?' in path) "&" else "?") + cursorKey + "=" + encode(cursor!!))
            rows += page.items()
            if (page.isNull("next_cursor") || !page.has("next_cursor")) return rows
            val next = page.get("next_cursor").toString()
            if (next == cursor) return rows
            cursor = next
        }
        return rows
    }

    suspend fun bytes(path: String): ByteArray = withContext(Dispatchers.IO) { request(path,"GET",null,null) }

    suspend fun streamMessage(path:String, data:JSONObject, onPreview:suspend (String)->Unit):JSONObject =
        withContext(Dispatchers.IO) {
            require(path.startsWith("/") && !path.startsWith("//"))
            val connection=URI(base+path).toURL().openConnection() as HttpURLConnection
            try {
                connection.requestMethod="POST"
                connection.instanceFollowRedirects=false
                connection.connectTimeout=15000
                connection.readTimeout=30000
                connection.setRequestProperty("Accept","application/x-ndjson")
                connection.setRequestProperty("Content-Type","application/json")
                credential?.let {connection.setRequestProperty("Authorization","Bearer $it")}
                val body=data.toString().toByteArray(Charsets.UTF_8)
                connection.doOutput=true
                connection.setFixedLengthStreamingMode(body.size)
                connection.outputStream.use {it.write(body)}
                checkStatus(connection)
                connection.inputStream.buffered().use {input->
                    while(true) {
                        ensureActive()
                        val event=JSONObject(input.readEventLine() ?: throw IOException("Answer stream ended early"))
                        when(event.string("type")) {
                            "preview" -> onPreview(event.string("answer"))
                            "final" -> return@withContext event.getJSONObject("message")
                            "error" -> throw ApiException(event.getInt("status"),event.string("code"))
                        }
                    }
                }
                @Suppress("UNREACHABLE_CODE")
                throw IOException("Answer stream ended early")
            } finally {
                connection.disconnect()
            }
        }

    private fun checkStatus(connection:HttpURLConnection) {
        val status=connection.responseCode
        if(status !in 200..299) {
            val error=connection.errorStream?.use {it.readAtMost(16384).toString(Charsets.UTF_8)}.orEmpty()
            val detail=runCatching {JSONObject(error).optJSONObject("detail")?.optString("code")}.getOrNull()
            throw ApiException(status,detail?.takeIf {it.isNotBlank()} ?: "request_failed")
        }
    }

    private fun request(path: String, method: String, body: ByteArray?, type: String?): ByteArray {
        require(path.startsWith("/") && !path.startsWith("//"))
        val connection = URI(base + path).toURL().openConnection() as HttpURLConnection
        try {
            connection.requestMethod = method
            connection.instanceFollowRedirects = false
            connection.connectTimeout = 15000
            connection.readTimeout = 180000
            connection.setRequestProperty("Accept","application/json")
            credential?.let { connection.setRequestProperty("Authorization","Bearer $it") }
            if (body != null) {
                connection.doOutput = true
                connection.setRequestProperty("Content-Type",type)
                connection.setFixedLengthStreamingMode(body.size)
                connection.outputStream.use { it.write(body) }
            }
            checkStatus(connection)
            return connection.inputStream.use { input ->
                val result = input.readAtMost(32*1024*1024 + 1)
                if(result.size > 32*1024*1024) throw IOException("Response too large")
                result
            }
        } finally {
            connection.disconnect()
        }
    }

    suspend fun download(path:String,size:Long,onChunk:suspend (Int,ByteArray)->Unit) = withContext(Dispatchers.IO) {
        require(path.startsWith("/") && !path.startsWith("//") && size in 1..524288000L)
        val connection=URI(base+path).toURL().openConnection() as HttpURLConnection
        try {
            connection.instanceFollowRedirects=false
            connection.connectTimeout=15000
            connection.readTimeout=30000
            credential?.let {connection.setRequestProperty("Authorization","Bearer $it")}
            checkStatus(connection)
            connection.inputStream.buffered().use {input ->
                var left=size
                var index=0
                while(left>0) {
                    ensureActive()
                    val wanted=minOf(left,1024L*1024).toInt()
                    val bytes=input.readAtMost(wanted)
                    if(bytes.size!=wanted) throw IOException("Incomplete download")
                    onChunk(index++,bytes)
                    left-=bytes.size
                }
                if(input.read()!=-1) throw IOException("Download size mismatch")
            }
        } finally {connection.disconnect()}
    }

    suspend fun multipart(path: String, method: String, fields: Map<String,String>, files: List<UploadPart>): JSONObject =
        withContext(Dispatchers.IO) {
            val boundary = "FocusFlow" + UUID.randomUUID().toString().replace("-","")
            val output = java.io.ByteArrayOutputStream()
            fun write(text: String) = output.write(text.toByteArray(Charsets.UTF_8))
            for ((name,value) in fields) {
                require(name.matches(Regex("[a-z_]+")))
                write("--$boundary\r\nContent-Disposition: form-data; name=\"$name\"\r\n\r\n$value\r\n")
            }
            files.forEach { file ->
                require(file.field.matches(Regex("[a-z_]+")))
                val safe = file.name.replace(Regex("[^a-zA-Z0-9._-]"),"_").take(200)
                write("--$boundary\r\nContent-Disposition: form-data; name=\""+file.field+"\"; filename=\"$safe\"\r\nContent-Type: application/octet-stream\r\n\r\n")
                output.write(file.bytes)
                write("\r\n")
            }
            write("--$boundary--\r\n")
            val result=request(path,method,output.toByteArray(),"multipart/form-data; boundary=$boundary")
            if(result.isEmpty()) JSONObject() else JSONObject(result.toString(Charsets.UTF_8))
        }

    suspend fun upload(context: Context, course: Long, uri: Uri, onProgress: suspend (Float)->Unit = {}): String = withContext(Dispatchers.IO) {
        val metadata = metadata(context,uri)
        require(metadata.size in 1..524288000L) { "影片須小於 500 MiB，且來源需提供檔案大小" }
        val start = json("/courses/$course/uploads","POST",obj("filename" to metadata.name,"size" to metadata.size))
        val id = start.getString("id")
        val chunkSize = start.getInt("chunk_size").coerceIn(1,8*1024*1024)
        var offset=0L
        context.contentResolver.openInputStream(uri)?.use { input ->
            while (offset<metadata.size) {
                val data=input.readAtMost(minOf(chunkSize.toLong(),metadata.size-offset).toInt())
                if(data.isEmpty()) throw IOException("File ended early")
                val response=JSONObject(request("/courses/$course/uploads/$id/chunks?offset=$offset","PUT",data,"application/octet-stream").toString(Charsets.UTF_8))
                offset += data.size
                if (response.getLong("received")!=offset) throw IOException("Upload offset mismatch")
                onProgress(offset.toFloat()/metadata.size)
            }
        } ?: throw IOException("Cannot open file")
        id
    }
}

// Bound an NDJSON event before allocating its JSON object.
private fun java.io.InputStream.readEventLine():String? {
    val buffer=java.io.ByteArrayOutputStream()
    while(true) {
        when(val byte=read()) {
            -1 -> return null
            10 -> return buffer.toString("UTF-8")
            else -> {
                if(buffer.size()>=256*1024) throw IOException("Stream event too large")
                buffer.write(byte)
            }
        }
    }
}

// Bounded input compatible with Android API 26.
private fun java.io.InputStream.readAtMost(limit: Int): ByteArray {
    require(limit >= 0)
    val output = java.io.ByteArrayOutputStream(minOf(limit, 8192))
    val buffer = ByteArray(8192)
    var left = limit
    while (left > 0) {
        val count = read(buffer, 0, minOf(left, buffer.size))
        if (count < 0) break
        if (count == 0) {
            val next = read()
            if (next < 0) break
            output.write(next)
            left--
        } else {
            output.write(buffer, 0, count)
            left -= count
        }
    }
    return output.toByteArray()
}

data class FileMeta(val name: String,val size: Long)
data class UploadPart(val field: String,val name: String,val bytes: ByteArray)

fun metadata(context: Context,uri: Uri): FileMeta {
    context.contentResolver.query(uri,arrayOf(OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE),null,null,null)?.use {
        if(it.moveToFirst()) return FileMeta(it.getString(0) ?: "upload.mp4",if(it.isNull(1)) -1 else it.getLong(1))
    }
    return FileMeta("upload.mp4",-1)
}

suspend fun readPart(context: Context,uri: Uri,field: String,limit: Int): UploadPart = withContext(Dispatchers.IO) {
    val data = context.contentResolver.openInputStream(uri)?.use { it.readAtMost(limit+1) } ?: throw IOException("Cannot open file")
    require(data.size<=limit) { "檔案超過容量限制" }
    UploadPart(field,metadata(context,uri).name,data)
}
