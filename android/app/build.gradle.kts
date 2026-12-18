plugins {
  alias(libs.plugins.android.application)
  alias(libs.plugins.compose.compiler)
  alias(libs.plugins.chaquopy)
}

// The research logic is the same Python the Streamlit web app runs (repository root).
// Only these files are copied into the APK; .env, history/ and the rest stay out.
val sharedPython = listOf(
  "research.py", "naver.py", "crawler.py", "gemini.py", "prompts.py", "report.py", "history.py", "config.py",
)
val sharedPythonDir = layout.buildDirectory.dir("generated/sharedPython")
val copySharedPython by tasks.registering(Sync::class) {
  from(rootDir.parentFile) { include(sharedPython) }
  into(sharedPythonDir)
}

android {
  namespace = "io.github.fcshub.naverresearch"
  compileSdk = 36
  defaultConfig {
    applicationId = "io.github.fcshub.naverresearch"
    minSdk = 26
    targetSdk = 36
    versionCode = 1
    versionName = "1.0"
    // arm64-v8a covers almost every current Android phone. `-PwithEmulatorAbi` adds x86_64 for the emulator.
    ndk {
      abiFilters += listOf("arm64-v8a")
      if (project.hasProperty("withEmulatorAbi")) abiFilters += listOf("x86_64")
    }
  }

  buildTypes {
    release {
      isMinifyEnabled = false
      // Personal sideloaded app: sign with this PC's debug key so updates install over each other.
      signingConfig = signingConfigs.getByName("debug")
    }
  }
  compileOptions {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
  }
  buildFeatures {
    compose = true
    aidl = false
    buildConfig = false
    shaders = false
  }
  packaging {
    resources {
      excludes += "/META-INF/{AL2.0,LGPL2.1}"
    }
  }
}

chaquopy {
  defaultConfig {
    version = "3.13"
    pip {
      install("requests")
      install("beautifulsoup4")
      install("python-dotenv")
    }
  }
  sourceSets {
    getByName("main") {
      srcDir("src/main/python")
      srcDir(sharedPythonDir)
    }
  }
}

tasks.configureEach {
  if (name.startsWith("merge") && name.endsWith("PythonSources")) dependsOn(copySharedPython)
}

kotlin {
  jvmToolchain(17)
}

dependencies {
  val composeBom = platform(libs.androidx.compose.bom)
  implementation(composeBom)

  implementation(libs.androidx.core.ktx)
  implementation(libs.androidx.lifecycle.runtime.ktx)
  implementation(libs.androidx.activity.compose)
  implementation(libs.androidx.lifecycle.runtime.compose)
  implementation(libs.androidx.lifecycle.viewmodel.compose)
  implementation(libs.kotlinx.coroutines.android)

  implementation(libs.androidx.compose.ui)
  implementation(libs.androidx.compose.ui.tooling.preview)
  implementation(libs.androidx.compose.material3)
  implementation(libs.androidx.compose.material.icons.core)
  debugImplementation(libs.androidx.compose.ui.tooling)

  implementation(libs.markwon.core)
  implementation(libs.markwon.tables)

  testImplementation(libs.junit)
}
