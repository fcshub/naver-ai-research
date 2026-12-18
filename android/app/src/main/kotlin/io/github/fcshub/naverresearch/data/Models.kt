package io.github.fcshub.naverresearch.data

import org.json.JSONArray
import org.json.JSONObject

private fun JSONArray.strings(): List<String> = List(length()) { getString(it) }
private fun JSONArray.ints(): List<Int> = List(length()) { getInt(it) }
private fun <T> JSONArray.objects(map: (JSONObject) -> T): List<T> = List(length()) { map(getJSONObject(it)) }

data class ModeOption(val key: String, val label: String, val hint: String, val useLocal: Boolean)

data class SourceOption(val key: String, val label: String)

/** Choices for the input screen; they come from Python so web and app offer the same ones. */
/** A console page where the real per-key usage of Gemini or NAVER is shown (research.USAGE_LINKS). */
data class UsageLink(val label: String, val url: String, val hint: String)

data class OptionsMeta(
  val modes: List<ModeOption>,
  val sources: List<SourceOption>,
  val displayOptions: List<Int>,
  val analyzeOptions: List<Int>,
  val sortOptions: List<String>,
  val recencyOptions: List<String>,
  val autoModel: String,
  val defaultSort: String,
  val defaultRecency: String,
  val usageLinks: List<UsageLink> = emptyList(),
) {
  companion object {
    fun parse(json: String): OptionsMeta {
      val o = JSONObject(json)
      val defaults = o.getJSONObject("defaults")
      return OptionsMeta(
        modes = o.getJSONArray("modes").objects {
          ModeOption(it.getString("key"), it.getString("label"), it.getString("hint"), it.getBoolean("use_local"))
        },
        sources = o.getJSONArray("sources").objects { SourceOption(it.getString("key"), it.getString("label")) },
        displayOptions = o.getJSONArray("display_options").ints(),
        analyzeOptions = o.getJSONArray("analyze_options").ints(),
        sortOptions = o.getJSONArray("sort_options").strings(),
        recencyOptions = o.getJSONArray("recency_options").strings(),
        autoModel = o.getString("auto_model"),
        usageLinks = o.optJSONArray("usage_links")?.objects {
          UsageLink(it.getString("label"), it.getString("url"), it.getString("hint"))
        } ?: emptyList(),
        defaultSort = defaults.getString("sort_label"),
        defaultRecency = defaults.getString("recency_label"),
      )
    }
  }
}

data class Notice(val warning: Boolean, val text: String)

data class SourceItem(
  val number: Int,
  val title: String,
  val url: String,
  val label: String,
  val meta: String,
  val description: String,
  val sponsored: Boolean,
  val analyzed: Boolean,
)

data class ChatMessage(val fromUser: Boolean, val markdown: String)

/** One finished research, formatted by mobile_bridge.build_view. */
data class RunView(
  val id: String,
  val topic: String,
  val meta: String,
  val chips: List<Pair<String, Int>>,
  val errors: List<String>,
  val notices: List<Notice>,
  val answerMarkdown: String,
  val modelLabel: String,
  val citedCount: Int,
  val citedMarkdown: String,
  val placesCount: Int,
  val placesMarkdown: String,
  val mapNote: String,
  val extracts: List<String>,
  val detailsMarkdown: String,
  val sourceLabels: List<String>,
  val sources: List<SourceItem>,
  val chat: List<ChatMessage>,
) {
  companion object {
    fun parse(o: JSONObject): RunView = RunView(
      id = o.getString("id"),
      topic = o.getString("topic"),
      meta = o.optString("meta"),
      chips = o.getJSONArray("chips").objects { it.getString("label") to it.getInt("value") },
      errors = o.getJSONArray("errors").strings(),
      notices = o.getJSONArray("notices").objects { Notice(it.optString("level") == "warning", it.getString("text")) },
      answerMarkdown = o.getString("answer_markdown"),
      modelLabel = o.optString("model_label"),
      citedCount = o.optInt("cited_count"),
      citedMarkdown = o.optString("cited_markdown"),
      placesCount = o.optInt("places_count"),
      placesMarkdown = o.optString("places_markdown"),
      mapNote = o.optString("map_note"),
      extracts = o.getJSONArray("extracts").strings(),
      detailsMarkdown = o.optString("details_markdown"),
      sourceLabels = o.getJSONArray("source_labels").strings(),
      sources = o.getJSONArray("sources").objects {
        SourceItem(
          number = it.getInt("number"),
          title = it.getString("title"),
          url = it.getString("url"),
          label = it.getString("label"),
          meta = it.optString("meta"),
          description = it.optString("description"),
          sponsored = it.optBoolean("sponsored"),
          analyzed = it.optBoolean("analyzed"),
        )
      },
      chat = o.getJSONArray("chat").objects { ChatMessage(it.getString("role") == "user", it.getString("markdown")) },
    )
  }
}

data class HistoryRecord(val id: String, val created: String, val topic: String, val count: Int) {
  companion object {
    fun parseList(json: String): List<HistoryRecord> = JSONArray(json).objects {
      HistoryRecord(it.getString("id"), it.optString("created"), it.optString("topic"), it.optInt("count"))
    }
  }
}

data class ModelChoice(val id: String, val displayName: String)
