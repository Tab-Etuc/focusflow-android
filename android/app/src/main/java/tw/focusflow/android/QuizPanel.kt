package tw.focusflow.android

import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import org.json.JSONArray
import org.json.JSONObject

@Composable
fun QuizPanel(api:Api,course:Long,video:Long,onCitation:(Long,Long)->Unit) {
    val path="/courses/$course/videos/$video/quiz"
    val op=rememberOperation()
    var quiz by remember { mutableStateOf<JSONObject?>(null) }
    var grade by remember { mutableStateOf<JSONObject?>(null) }
    val answers=remember { mutableStateMapOf<Int,Int>() }
    Section("AI 互動測驗") {
        if(quiz==null) Action("產生三題練習",!op.busy) {
            op.run { quiz=api.json(path,"POST");answers.clear();grade=null }
        }
        quiz?.let { data ->
            val questions=data.items("questions")
            questions.forEachIndexed { index,question ->
                Text("${index+1}. ${question.string("question")}",style=MaterialTheme.typography.titleSmall)
                val options=question.getJSONArray("options")
                for (i in 0 until options.length()) {
                    Row(Modifier.fillMaxWidth().testTag("quiz-option-$index-$i").selectable(answers[index]==i,enabled=grade==null && !op.busy,
                        role=Role.RadioButton,onClick={answers[index]=i}).padding(vertical=6.dp),
                        verticalAlignment=Alignment.CenterVertically) {
                        RadioButton(selected=answers[index]==i,onClick=null)
                        Text("${'A'+i}. ${options.getString(i)}",Modifier.padding(start=8.dp))
                    }
                }
                grade?.items()?.getOrNull(index)?.let { result ->
                    Text(if(result.optBoolean("correct")) "答對" else "正解：${'A'+result.optInt("correct_index")}",color=Teal)
                    Text(result.string("explanation"))
                    result.items("citations").forEach { cite ->
                        Tile("${cite.string("title")} · ${timestamp(cite.optLong("start_ms"))}",cite.string("text")){
                            onCitation(cite.getLong("video_id"),cite.getLong("start_ms"))
                        }
                    }
                }
                HorizontalDivider()
            }
            if(grade==null) Action("提交測驗",!op.busy && answers.size==questions.size){
                op.run { grade=api.json(path+"/${data.getLong("id")}/grade","POST",
                    obj("answers" to JSONArray(questions.indices.map{answers.getValue(it)}))) }
            } else {
                Text("得分：${grade?.optInt("score")} / ${grade?.optInt("total")}",style=MaterialTheme.typography.titleLarge)
                Action("重新練習"){answers.clear();grade=null}
            }
        }
        OperationStatus(op)
    }
}
