package io.github.fcshub.naverresearch

import android.app.Application
import android.os.Handler
import android.os.Looper
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import io.github.fcshub.naverresearch.data.HistoryRecord
import io.github.fcshub.naverresearch.data.ModelChoice
import io.github.fcshub.naverresearch.data.OptionsMeta
import io.github.fcshub.naverresearch.data.ProgressEvent
import io.github.fcshub.naverresearch.data.PythonBridge
import io.github.fcshub.naverresearch.data.ResearchListener
import io.github.fcshub.naverresearch.data.RunView
import io.github.fcshub.naverresearch.data.SecureSettings
import io.github.fcshub.naverresearch.data.Settings
import io.github.fcshub.naverresearch.data.VoiceRecorder
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.atomic.AtomicBoolean

sealed interface Screen {
  data object Home : Screen
  data class Result(val runId: String) : Screen
  data object History : Screen
  data object Settings : Screen
}

/** What the input screen holds. Mirrors the web app's form and 상세 설정. */
class FormState {
  var mode by mutableStateOf("auto")
  var topic by mutableStateOf("")
  var request by mutableStateOf("")
  var sources by mutableStateOf(setOf("blog"))
  var useBody by mutableStateOf(true)
  var useLocalOverride by mutableStateOf<Boolean?>(null) // null: the mode's default
  var useAiPlan by mutableStateOf(true)
  var display by mutableStateOf(30)
  var sortLabel by mutableStateOf("")
  var analyzeCount by mutableStateOf(100)
  var recencyLabel by mutableStateOf("")
  var customQueriesOn by mutableStateOf(false)
  var customQueries by mutableStateOf("")
  var customQuestionOn by mutableStateOf(false)
  var customQuestion by mutableStateOf("")

  fun useLocal(meta: OptionsMeta?): Boolean =
    useLocalOverride ?: (meta?.modes?.firstOrNull { it.key == mode }?.useLocal ?: true)
}

data class Progress(
  val stage: String,
  val notes: List<Pair<String, String>> = emptyList(),
  val fraction: Float? = null,
  val fractionText: String = "",
  val answer: String = "",
  val retrying: String = "",
  val stopping: Boolean = false,
) {
  fun apply(event: ProgressEvent): Progress = when (event) {
    is ProgressEvent.Stage -> copy(stage = event.label, fraction = null, fractionText = "")
    is ProgressEvent.Note -> copy(notes = notes + (event.icon to event.text))
    is ProgressEvent.Progress -> copy(fraction = event.fraction, fractionText = event.text)
    is ProgressEvent.Delta -> copy(answer = answer + event.text, retrying = "")
    is ProgressEvent.Reset -> copy(answer = "", retrying = event.message)
  }
}

data class DirectReply(val question: String, val reply: String)

data class ChatProgress(val question: String, val answer: String = "", val retrying: String = "")

/** What is being said: the topic of a research or a question about its result. */
enum class VoiceTarget { TOPIC, QUESTION }

/** [listening]: the microphone is on; otherwise the recording is being written down. */
data class Voice(val target: VoiceTarget, val listening: Boolean = true)

class MainViewModel(app: Application) : AndroidViewModel(app) {
  private val main = Handler(Looper.getMainLooper())
  private val store = SecureSettings(app)
  private val cancelFlag = AtomicBoolean(false)

  var ready by mutableStateOf(false); private set
  var startupError by mutableStateOf<String?>(null); private set
  var meta by mutableStateOf<OptionsMeta?>(null); private set
  var settings by mutableStateOf(Settings()); private set
  val form = FormState()

  var backStack by mutableStateOf(listOf<Screen>(Screen.Home)); private set
  val screen: Screen get() = backStack.last()

  var progress by mutableStateOf<Progress?>(null); private set
  var message by mutableStateOf<String?>(null)
  var direct by mutableStateOf<DirectReply?>(null); private set

  var view by mutableStateOf<RunView?>(null); private set
  var viewError by mutableStateOf<String?>(null); private set
  var chat by mutableStateOf<ChatProgress?>(null); private set
  var chatError by mutableStateOf<String?>(null)

  var voice by mutableStateOf<Voice?>(null); private set
  private var recorder: VoiceRecorder? = null

  var history by mutableStateOf<List<HistoryRecord>>(emptyList()); private set
  var models by mutableStateOf<List<ModelChoice>>(emptyList()); private set
  var modelsMessage by mutableStateOf<String?>(null); private set
  var modelsLoading by mutableStateOf(false); private set

  init {
    viewModelScope.launch(Dispatchers.IO) {
      try {
        val loaded = store.load()
        PythonBridge.start(app)
        val options = OptionsMeta.parse(PythonBridge.call("options_meta"))
        val records = HistoryRecord.parseList(PythonBridge.call("history_list"))
        withContext(Dispatchers.Main) {
          settings = loaded
          meta = options
          form.sortLabel = options.defaultSort
          form.recencyLabel = options.defaultRecency
          history = records
          ready = true
          if (!loaded.complete) navigate(Screen.Settings)
        }
      } catch (e: Throwable) {
        withContext(Dispatchers.Main) { startupError = e.message ?: e.toString() }
      }
    }
  }

  // ------------------------------------------------------------ navigation
  fun navigate(target: Screen) {
    backStack = backStack + target
  }

  fun back(): Boolean {
    if (backStack.size <= 1) return false
    backStack = backStack.dropLast(1)
    return true
  }

  // ------------------------------------------------------------ settings
  fun saveSettings(new: Settings) {
    settings = new
    viewModelScope.launch(Dispatchers.IO) { store.save(new) }
  }

  fun loadModels(geminiKey: String) {
    if (geminiKey.isBlank()) {
      modelsMessage = "Gemini API 키를 먼저 입력하세요."
      return
    }
    modelsLoading = true
    modelsMessage = null
    val keys = settings.copy(geminiKey = geminiKey).toKeysJson()
    viewModelScope.launch(Dispatchers.IO) {
      val result = runCatching { JSONObject(PythonBridge.call("list_models", keys)) }
      withContext(Dispatchers.Main) {
        modelsLoading = false
        result.onSuccess { o ->
          if (o.getString("type") == "ok") {
            val list = o.getJSONArray("models")
            models = List(list.length()) {
              val m = list.getJSONObject(it)
              ModelChoice(m.getString("id"), m.getString("display_name"))
            }
            if (models.isEmpty()) modelsMessage = "사용할 수 있는 모델이 없습니다."
          } else {
            modelsMessage = o.optString("message")
          }
        }.onFailure { modelsMessage = it.message }
      }
    }
  }

  // ------------------------------------------------------------ input helpers
  fun setMode(key: String) {
    form.mode = key
    form.useLocalOverride = null
  }

  /** Fill the editable query list / question with what the web app would use. */
  fun prefillCustomQueries() {
    val topic = form.topic
    val mode = form.mode
    viewModelScope.launch(Dispatchers.IO) {
      val list = runCatching { JSONArray(PythonBridge.call("suggest_queries", topic, mode)) }.getOrNull()
      val text = list?.let { a -> List(a.length()) { a.getString(it) }.joinToString("\n") } ?: topic
      withContext(Dispatchers.Main) { if (form.customQueries.isBlank()) form.customQueries = text }
    }
  }

  fun prefillCustomQuestion() {
    val topic = form.topic
    viewModelScope.launch(Dispatchers.IO) {
      val text = runCatching { PythonBridge.call("default_question", topic) }.getOrDefault("")
      withContext(Dispatchers.Main) { if (form.customQuestion.isBlank()) form.customQuestion = text }
    }
  }

  fun estimatedCalls(): Int {
    val plan = if (form.useAiPlan) 1 else 0
    return if (!form.useBody) plan + 1 else plan + (form.analyzeCount + 14) / 15 + 1 // research.estimated_calls
  }

  private fun optionsJson(): String {
    val order = meta?.sources?.map { it.key } ?: listOf("blog")
    return JSONObject()
      .put("topic", form.topic.trim())
      .put("mode", form.mode)
      .put("request", form.request.trim())
      .put("sources", JSONArray(order.filter { it in form.sources }))
      .put("use_ai_plan", form.useAiPlan)
      .put("use_body", form.useBody)
      .put("use_local", form.useLocal(meta))
      .put(
        "custom_queries",
        JSONArray(if (form.customQueriesOn) form.customQueries.lines().map { it.trim() }.filter { it.isNotEmpty() } else emptyList()),
      )
      .put("display", form.display)
      .put("sort_label", form.sortLabel)
      .put("analyze_count", form.analyzeCount)
      .put("recency_label", form.recencyLabel)
      .put("question", if (form.customQuestionOn) form.customQuestion.trim() else "")
      .put("model", settings.model)
      .toString()
  }

  private fun listener(onEvent: (ProgressEvent) -> Unit) =
    ResearchListener(onEvent = { event -> main.post { onEvent(event) } }, cancelled = { cancelFlag.get() })

  // ------------------------------------------------------------ research
  fun startResearch() {
    if (progress != null || !ready) return
    message = null
    direct = null
    when {
      form.topic.isBlank() -> { message = "먼저 조사 주제를 입력하세요."; return }
      form.sources.isEmpty() -> { message = "상세 설정에서 검색할 곳을 하나 이상 고르세요."; return }
      !settings.complete -> { message = "설정에서 NAVER·Gemini 키를 먼저 입력하세요."; return }
    }
    cancelFlag.set(false)
    progress = Progress(stage = "조사를 시작합니다...")
    val options = optionsJson()
    val keys = settings.toKeysJson()
    val events = listener { event -> progress = progress?.apply(event) }
    viewModelScope.launch(Dispatchers.IO) {
      val result = runCatching { JSONObject(PythonBridge.call("run_research", options, keys, events)) }
      main.post {
        progress = null
        result.onSuccess { o ->
          when (o.getString("type")) {
            "run" -> {
              view = RunView.parse(o.getJSONObject("view"))
              viewError = null
              chat = null
              o.optString("warning").takeIf { it.isNotBlank() }?.let { message = it }
              navigate(Screen.Result(o.getString("id")))
              refreshHistory()
            }
            "direct" -> direct = DirectReply(o.getString("question"), o.getString("reply"))
            "cancelled" -> message = "조사를 멈췄습니다."
            else -> message = o.optString("message", "알 수 없는 오류")
          }
        }.onFailure { message = it.message ?: it.toString() }
      }
    }
  }

  fun cancel() {
    cancelFlag.set(true)
    progress = progress?.copy(stopping = true, stage = "멈추는 중입니다...")
    chat?.let { chat = it.copy(retrying = "멈추는 중입니다...") }
  }

  // ------------------------------------------------------------ results
  fun openRun(id: String) {
    if (view?.id != id) {
      view = null
      viewError = null
      chat = null
      viewModelScope.launch(Dispatchers.IO) {
        val result = runCatching { JSONObject(PythonBridge.call("get_view", id)) }
        withContext(Dispatchers.Main) {
          result.onSuccess { o ->
            if (o.getString("type") == "ok") view = RunView.parse(o.getJSONObject("view"))
            else viewError = o.optString("message")
          }.onFailure { viewError = it.message }
        }
      }
    }
    navigate(Screen.Result(id))
  }

  fun ask(question: String) {
    val current = view ?: return
    if (question.isBlank() || chat != null) return
    chatError = null
    cancelFlag.set(false)
    chat = ChatProgress(question.trim())
    val keys = settings.toKeysJson()
    val events = listener { event ->
      chat = chat?.let {
        when (event) {
          is ProgressEvent.Delta -> it.copy(answer = it.answer + event.text, retrying = "")
          is ProgressEvent.Reset -> it.copy(answer = "", retrying = event.message)
          else -> it
        }
      }
    }
    viewModelScope.launch(Dispatchers.IO) {
      val result = runCatching { JSONObject(PythonBridge.call("followup", current.id, question.trim(), keys, events)) }
      main.post {
        chat = null
        result.onSuccess { o ->
          when (o.getString("type")) {
            "ok" -> view = RunView.parse(o.getJSONObject("view"))
            "cancelled" -> chatError = "질문을 멈췄습니다."
            else -> chatError = o.optString("message")
          }
        }.onFailure { chatError = it.message }
      }
    }
  }

  // ------------------------------------------------------------ voice
  fun voiceProblem(target: VoiceTarget, problem: String?) {
    if (target == VoiceTarget.TOPIC) message = problem else chatError = problem
  }

  fun startVoice(target: VoiceTarget) {
    if (voice != null || !ready) return
    if (settings.geminiKey.isBlank()) return voiceProblem(target, "설정에서 Gemini 키를 먼저 입력하세요.")
    voiceProblem(target, null)
    recorder = VoiceRecorder.start(onFull = { main.post(::finishVoice) })
      ?: return voiceProblem(target, "마이크를 켜지 못했습니다. 다른 앱이 쓰고 있지 않은지 확인하세요.")
    voice = Voice(target)
  }

  /** Writes down what was said. A topic goes into the form for the user to check; a question is asked at once. */
  fun finishVoice() {
    val said = recorder ?: return
    recorder = null
    val asked = (voice ?: return).copy(listening = false)
    voice = asked
    val runId = view?.id
    val keys = settings.toKeysJson()
    viewModelScope.launch(Dispatchers.IO) {
      val result = runCatching { JSONObject(PythonBridge.call("transcribe", said.finish(), asked.target.name.lowercase(), keys)) }
      withContext(Dispatchers.Main) {
        if (voice !== asked) return@withContext // left meanwhile
        voice = null
        result.onSuccess { o ->
          when {
            o.getString("type") != "ok" -> voiceProblem(asked.target, o.optString("message"))
            asked.target == VoiceTarget.QUESTION -> if (view?.id == runId) ask(o.getString("question"))
            else -> {
              form.topic = o.getString("topic")
              o.getString("request").takeIf { it.isNotBlank() }?.let { form.request = it }
            }
          }
        }.onFailure { voiceProblem(asked.target, it.message ?: it.toString()) }
      }
    }
  }

  fun cancelVoice() {
    recorder?.cancel()
    recorder = null
    voice = null
  }

  override fun onCleared() = cancelVoice()

  /** Writes the export file and returns its path ("" when it failed). */
  suspend fun export(id: String, kind: String): String = withContext(Dispatchers.IO) {
    runCatching { PythonBridge.call("export", id, kind) }.getOrDefault("")
  }

  fun deleteRun(id: String) {
    viewModelScope.launch(Dispatchers.IO) {
      runCatching { PythonBridge.call("history_delete", id) }
      withContext(Dispatchers.Main) {
        if (view?.id == id) view = null
        backStack = backStack.filterNot { it is Screen.Result && it.runId == id }.ifEmpty { listOf(Screen.Home) }
        refreshHistory()
      }
    }
  }

  fun refreshHistory() {
    viewModelScope.launch(Dispatchers.IO) {
      val records = runCatching { HistoryRecord.parseList(PythonBridge.call("history_list")) }.getOrNull()
      withContext(Dispatchers.Main) { if (records != null) history = records }
    }
  }

  fun dismissDirect() {
    direct = null
  }
}
