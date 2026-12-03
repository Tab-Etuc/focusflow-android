package tw.focusflow.android

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.selection.toggleable
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch
import org.json.JSONObject

val Teal=Color(0xFF176B63)
val Ink=Color(0xFF172B2A)
val roleNames=mapOf("student" to "學生","teacher" to "教師","admin" to "管理員")
val stateNames=mapOf("draft" to "草稿","published" to "已發布","archived" to "已封存","completed" to "已完成","queued" to "等待處理","processing" to "處理中","partial" to "部分成功","failed" to "失敗","approved" to "已核准","abandoned" to "已放棄","uploaded" to "已上傳","uploading" to "上傳中","upload_failed" to "上傳失敗","upload_unknown" to "上傳結果不明","rejected" to "已退回","open" to "待處理","resolved" to "已解決","closed" to "已關閉")
fun statusName(status:String)=stateNames[status] ?: status

class Operation(private val scope: CoroutineScope) {
    var busy by mutableStateOf(false)
        private set
    var notice by mutableStateOf("")
    var error by mutableStateOf(false)
        private set
    fun run(success: String = "", block: suspend ()->Unit) {
        if (busy) return
        busy=true
        notice=""
        error=false
        scope.launch {
            try { block(); if(success.isNotBlank()) notice=success }
            catch (cancel: CancellationException) { throw cancel }
            catch (e: Exception) { notice=e.displayMessage(); error=true }
            finally { busy=false }
        }
    }
}
@Composable fun rememberOperation() : Operation {
    val scope=rememberCoroutineScope()
    return remember(scope) { Operation(scope) }
}
@Composable fun OperationStatus(op: Operation) {
    if(op.busy) LinearProgressIndicator(Modifier.fillMaxWidth())
    if(op.notice.isNotBlank()) Text(op.notice,modifier=Modifier.semantics {liveRegion=LiveRegionMode.Polite},color=if(op.error) MaterialTheme.colorScheme.error else Teal)
}
@Composable fun Page(content: @Composable ColumnScope.()->Unit) {
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(18.dp),
        verticalArrangement=Arrangement.spacedBy(14.dp),content=content)
}
@Composable fun Heading(title:String,description:String="") {
    Text(title,modifier=Modifier.semantics {heading()},style=MaterialTheme.typography.headlineMedium,color=Ink)
    if(description.isNotBlank()) Text(description,style=MaterialTheme.typography.bodyMedium,color=MaterialTheme.colorScheme.onSurfaceVariant)
}
@Composable fun Section(title:String,content:@Composable ColumnScope.()->Unit) {
    Card(colors=CardDefaults.cardColors(containerColor=Color.White),modifier=Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp),verticalArrangement=Arrangement.spacedBy(10.dp)) {
            Text(title,modifier=Modifier.semantics {heading()},style=MaterialTheme.typography.titleMedium,color=Teal)
            content()
        }
    }
}
@Composable fun Field(label:String,value:String,onChange:(String)->Unit,secret:Boolean=false,lines:Int=1) {
    OutlinedTextField(value,onChange,label={Text(label)},modifier=Modifier.fillMaxWidth(),singleLine=lines==1,minLines=lines,
        visualTransformation=if(secret) PasswordVisualTransformation() else VisualTransformation.None,
        keyboardOptions=KeyboardOptions(keyboardType=if(secret) KeyboardType.Password else KeyboardType.Text))
}
@Composable fun Action(label:String,enabled:Boolean=true,action:()->Unit) {
    Button(onClick=action,enabled=enabled,modifier=Modifier.fillMaxWidth()) { Text(label) }
}
@Composable fun CheckOption(label:String,checked:Boolean,onChange:(Boolean)->Unit) {
    Row(Modifier.fillMaxWidth().heightIn(min=48.dp).toggleable(value=checked,role=Role.Checkbox,onValueChange=onChange),
        verticalAlignment=Alignment.CenterVertically) {
        Checkbox(checked,onCheckedChange=null,modifier=Modifier.padding(horizontal=12.dp))
        Text(label)
    }
}
@Composable fun LinkButton(label:String,action:()->Unit) { TextButton(onClick=action) { Text(label) } }
@Composable fun Choice(label:String,value:String,choices:Map<String,String>,onChange:(String)->Unit) {
    var expanded by remember { mutableStateOf(false) }
    Box {
        OutlinedButton(onClick={expanded=true},modifier=Modifier.fillMaxWidth()) { Text("$label：${choices[value] ?: value}  ▾") }
        DropdownMenu(expanded,{expanded=false}) { choices.forEach { (key,display) ->
            DropdownMenuItem(text={Text(display)},onClick={onChange(key);expanded=false})
        } }
    }
}
@Composable fun Tile(title:String,subtitle:String="",action:()->Unit) {
    Card(Modifier.fillMaxWidth().heightIn(min=48.dp).clickable(role=Role.Button,onClick=action),colors=CardDefaults.cardColors(containerColor=Color.White)) {
        Column(Modifier.padding(16.dp),verticalArrangement=Arrangement.spacedBy(5.dp)) {
            Text(title,style=MaterialTheme.typography.titleMedium,color=Ink)
            if(subtitle.isNotBlank()) Text(subtitle,style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}
@Composable fun <T> Remote(key:Any?, loader:suspend ()->T,content:@Composable (T,()->Unit)->Unit) {
    var refresh by remember(key) { mutableIntStateOf(0) }
    var data by remember(key) { mutableStateOf<T?>(null) }
    var error by remember(key) { mutableStateOf("") }
    var loading by remember(key) { mutableStateOf(true) }
    LaunchedEffect(key,refresh) {
        loading=true;error=""
        try { data=loader() } catch(cancel:CancellationException) { throw cancel }
        catch(e:Exception) { if(e is ApiException && e.status in listOf(401,403,404)) data=null;error=e.displayMessage() }
        finally { loading=false }
    }
    if(loading) LinearProgressIndicator(Modifier.fillMaxWidth())
    if(error.isNotBlank()) {
        Text(error,color=MaterialTheme.colorScheme.error)
        Action("重新載入") { refresh++ }
    }
    data?.let { content(it) { refresh++ } }
}
@Composable fun Empty(text:String="目前沒有資料") { Text(text,color=MaterialTheme.colorScheme.onSurfaceVariant,modifier=Modifier.padding(8.dp)) }
@Composable fun Confirm(title:String,body:String,onDismiss:()->Unit,onConfirm:()->Unit) {
    AlertDialog(onDismissRequest=onDismiss,title={Text(title)},text={Text(body)},
        confirmButton={TextButton(onClick={onDismiss();onConfirm()}){Text("確認")}},
        dismissButton={TextButton(onClick=onDismiss){Text("取消")}})
}
