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

// Every computer must sign with the same key, or the phone refuses the APK as an update and the app
// (with the Naver/Gemini keys saved in it) has to be removed first. The key file is not in git:
// copy android/keystore/naver-research.keystore between computers yourself (see android/README.md).
val sharedKeystore = rootProject.file("keystore/naver-research.keystore")
val checkSharedKeystore by tasks.registering {
  val keystore = sharedKeystore
  doLast {
    if (!keystore.exists()) throw GradleException(
      "서명 키 파일이 없습니다: ${keystore.path}\n" +
        "기존 컴퓨터의 android/keystore/naver-research.keystore 를 같은 위치로 복사하세요. " +
        "다른 키로 빌드하면 폰에서 업데이트 설치가 안 되고, 앱을 지우면 저장한 API 키도 지워집니다."
    )
  }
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

  signingConfigs {
    // A copy of the debug key the first APK was signed with, so phones keep updating in place.
    create("shared") {
      storeFile = sharedKeystore
      storePassword = "android"
      keyAlias = "androiddebugkey"
      keyPassword = "android"
    }
  }

  buildTypes {
    release {
      isMinifyEnabled = false
      signingConfig = signingConfigs.getByName("shared")
    }
    debug {
      if (sharedKeystore.exists()) signingConfig = signingConfigs.getByName("shared")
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
  if (name == "preReleaseBuild") dependsOn(checkSharedKeystore)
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
