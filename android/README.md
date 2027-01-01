# 네이버 리서치 안드로이드 앱

웹 앱과 **같은 Python 조사 코드**(`research.py`, `naver.py`, `crawler.py`, `gemini.py`, `prompts.py`, `report.py`, `history.py`, `config.py`)를 폰 안에서 그대로 실행하는 안드로이드 앱입니다. 서버가 필요 없고, 앱이 폰에 저장된 본인 키로 네이버 API와 Gemini를 직접 호출합니다.

```
[웹]  app.py (Streamlit 화면) ───┐
                                 ├─▶ research.py · naver.py · crawler.py · gemini.py · prompts.py · report.py · history.py
[앱]  Kotlin 화면 → mobile_bridge.py ┘        (같은 파일. 빌드할 때 APK 안으로 복사됨)
```

- 조사 로직이나 프롬프트를 고치면 웹과 앱에 함께 반영됩니다. 앱은 다시 빌드해서 설치해야 반영됩니다.
- Python 실행은 [Chaquopy](https://chaquo.com/chaquopy/)가 맡습니다(Python 3.13).
- 화면은 Jetpack Compose로 만들었습니다. 한국어는 낱말 단위로 줄을 바꿉니다(Android 13 이상).

## 처음 설정

1. APK를 폰에 설치합니다. 아래 [설치](#폰에-설치) 참고.
2. 앱을 처음 열면 설정 화면이 나옵니다. 다음 세 값을 입력하고 **저장**을 누릅니다.
   - NAVER API HUB Client ID
   - NAVER API HUB Client Secret
   - Gemini API Key
3. 키는 이 폰 안에만 저장됩니다. Android Keystore의 키로 암호화하며, 백업 대상에서도 빠집니다.
4. 사용량은 웹 앱과 똑같이 본인 키의 한도에서 빠집니다.

## 말로 입력

조사 주제 칸이나 추가 질문 칸의 마이크를 누르고 말한 뒤 다시 누릅니다. 주제는 칸에 받아 적으니 확인하고 **조사 시작**을 누르세요. 질문은 바로 답합니다. 처음 한 번 마이크 권한을 묻습니다. 녹음은 글로 옮기려고 Gemini로 보내고 폰에 저장하지 않습니다. 화면을 벗어나면 녹음을 버립니다.

## 빌드 (이 PC, Linux)

필요한 도구는 `~/devtools`에 설치되어 있습니다(JDK 17, Android SDK). Chaquopy용 Python 3.13은 `uv python install 3.13`으로 설치되어 있습니다.

```bash
cd android
export JAVA_HOME=~/devtools/jdk17 ANDROID_HOME=~/devtools/android-sdk PATH=$HOME/.local/bin:$PATH
./gradlew assembleRelease
# 결과: app/build/outputs/apk/release/app-release.apk  (약 30MB, arm64 폰용)
```

- 에뮬레이터(x86_64)용 APK는 `./gradlew assembleDebug -PwithEmulatorAbi`로 만듭니다.
- Windows에서는 Android Studio로 `android` 폴더를 열어 빌드할 수 있습니다. Chaquopy가 쓸 Python 3.13이 PATH에 있어야 합니다(`py -3.13`).

## 서명 키 (다른 컴퓨터에서 빌드할 때)

APK는 `android/keystore/naver-research.keystore`로 서명합니다. 처음 APK를 만든 PC의 debug 키를 복사해 둔 파일입니다.

- 어느 컴퓨터에서 빌드하든 이 파일이 같아야 폰에서 **업데이트로 덮어 설치**됩니다. 그래야 앱에 저장한 네이버·Gemini 키와 조사 기록이 남습니다.
- 서명이 다르면 폰이 설치를 거부합니다. 그때 앱을 지우고 설치하면 저장한 키도 함께 지워집니다.
- 이 파일은 GitHub에 올리지 않습니다(`.gitignore`). 새 컴퓨터에는 USB나 개인 클라우드로 직접 복사해 같은 위치(`android/keystore/`)에 두세요.
- 파일이 없으면 `assembleRelease`가 안내 메시지를 내고 멈춥니다. 다른 키로 잘못 빌드하는 일을 막기 위해서입니다.
- 서명 확인: `apksigner verify --print-certs app-release.apk`의 SHA-256이 `bbfa80d7…6c8c14167712`이면 같은 키입니다.

## 폰에 설치

- **USB:** 폰에서 개발자 옵션 → USB 디버깅을 켜고 PC에 연결한 뒤 `adb install -r app-release.apk`를 실행합니다.
- **파일로:** APK를 폰으로 옮겨(카카오톡 나에게 보내기, 구글 드라이브 등) 파일을 엽니다. "출처를 알 수 없는 앱 설치"를 허용하라는 안내가 나오면 허용합니다.

## 문제 해결

- **앱이 열리자마자 꺼질 때:** 첫 실행에서 Python 파일을 푸는 도중 앱이 강제로 꺼지면, 덜 풀린 파일 때문에 다음 실행부터 Python이 시작되지 않을 수 있습니다. 설정 → 애플리케이션 → 네이버 리서치 → 저장공간 → **데이터 삭제**를 누른 뒤 다시 열고, 키를 다시 입력하세요.
- **"API key not valid" 같은 오류:** 설정 화면에서 키를 다시 확인하세요. 오류 문구는 Google·네이버가 보낸 내용을 그대로 보여 줍니다.
- **카페·지식iN·뉴스 결과가 없을 때:** NAVER API HUB의 Application에서 해당 검색 API를 켜야 합니다(웹 앱과 같음).

## 파일 구성

| 경로 | 역할 |
|---|---|
| `app/src/main/python/mobile_bridge.py` | Kotlin이 부르는 Python 함수. 결과는 JSON으로 돌려줍니다 |
| `app/build.gradle.kts` | Chaquopy 설정. 저장소 루트의 공통 Python 파일을 APK로 복사합니다 |
| `.../ResearchApp.kt` | 앱 시작 시 Python 시작(메인 스레드) |
| `.../data/PythonBridge.kt` | Python 함수 호출, 진행 상황 리스너 |
| `.../data/SecureSettings.kt` | API 키 암호화 저장 |
| `.../data/VoiceRecorder.kt`, `.../ui/VoiceButton.kt` | 말로 입력: 녹음과 마이크 버튼 |
| `.../MainViewModel.kt` | 화면 상태, 조사 실행·취소, 추가 질문 |
| `.../ui/*Screen.kt` | 입력·진행, 결과, 기록, 설정 화면 |
| `.../ui/Markdown.kt` | AI 답변(Markdown, `[3]` 출처 링크, 표) 표시 |

`mobile_bridge.py`는 저장소 루트의 `tests/test_research.py`에서 PC로도 테스트합니다.
