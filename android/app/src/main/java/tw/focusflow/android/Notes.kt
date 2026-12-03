package tw.focusflow.android

import androidx.compose.material3.Text
import androidx.compose.runtime.*

@Composable
fun Notes(store:SessionStore,owner:Long) {
    var text by remember(owner){mutableStateOf(store.loadNote(owner))}
    val op=rememberOperation()
    Page {
        Heading("離線筆記","僅儲存在此裝置的個人加密筆記，離線也可編輯。")
        Section("我的筆記") {
            Field("筆記內容",text,{if(it.length<=20000)text=it},lines=10)
            Text("${text.length} / 20000 字")
            Action("儲存筆記",!op.busy){op.run("已儲存於此裝置"){store.saveNote(owner,text)}}
            OperationStatus(op)
        }
    }
}
