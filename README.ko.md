<div align="center">

<img src="docs/icon.png" width="112" alt="GameDevKit 아이콘: 초록 바탕의 흰 공구함">

# GameDevKit

**결정은 내가 하고 작업은 AI 에이전트가 하도록 게임 프로젝트를 준비합니다.**

이미 있는 언리얼, 유니티, 고도 프로젝트에 에이전트 역할, 규칙, 계획부터 QA까지의 작업 흐름, 문서 양식을 넣어 줍니다.

[English](README.md) · **한국어**

[설치](#설치) · [두 허브와의 관계](#gamedevhub와-gameassethub) · [엔진과 AI 도구](#엔진과-ai-도구) · [안전장치](#안전장치) · [폴더](#폴더) · [변경 기록](CHANGELOG.md)

[![AGPL-3.0 라이선스](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)](LICENSE)
[![Python 3.11 이상](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](https://www.python.org/downloads/)

</div>

## 설치

**Python 3.11 이상**과 **Git**, 그리고 엔진에서 이미 만든 게임 프로젝트가 필요합니다.

### AI 에이전트에게 맡기기

게임 프로젝트 폴더에서 아래 문장을 붙여 넣으세요.

```text
https://github.com/SoftHamzzi/GameDevKit.git 저장소를 이 프로젝트 바깥에 클론하고 BOOTSTRAP.md를 읽어서 이 게임 프로젝트에 GameDevKit(작업 흐름, GameAssetHub MCP, GameDevHub 대시보드 포함)을 설치해 줘. 스스로 알아낼 수 없는 것만 나에게 물어봐 줘.
```

### 직접 실행하기

```sh
git clone https://github.com/SoftHamzzi/GameDevKit.git
cd GameDevKit
python setup.py --project "/path/to/game" --harness omp
```

윈도우에서는 `bootstrap.ps1`이 Python을 찾아 줍니다. 옵션은 같습니다.

```powershell
.\bootstrap.ps1 --project "C:/Projects/ExampleGame" --engine unreal --harness claude-code
```

`--harness`에는 쓰는 AI 도구를 적습니다. `omp`, `claude-code`, `codex`, `mixdog` 중 하나입니다. `--engine`을 빼면 엔진을 스스로 찾습니다. 옵션 없이 `python setup.py`만 실행하면 하나씩 물어봅니다.

| 옵션 | 하는 일 |
| --- | --- |
| `--verify` | 설치할 때와 같은 옵션에 붙이면 파일을 비교만 하고 쓰지 않습니다 |
| `--offline` | 네트워크를 쓰지 않고 설정만 만듭니다 |
| `--asset-hub-dir`, `--dashboard-dir` | 이미 있는 GameAssetHub, GameDevHub 폴더를 씁니다 |
| `--no-install-asset-hub`, `--no-install-dashboard` | 그 도구를 빼고 설치합니다 |
| `--values` | 이름과 경로를 JSON 파일에서 읽습니다. [PLACEHOLDERS.md](PLACEHOLDERS.md) 참고 |

만들 파일이 다른 내용으로 이미 있으면 아무것도 쓰지 않고 멈춥니다. 끝나면 대시보드를 여는 명령을 보여 줍니다. 전체 단계는 [BOOTSTRAP.md](BOOTSTRAP.md)에, 엔진과 Blender, 소리 도구 설치는 [설치 안내](docs/install/README.md)에 있습니다. 언리얼 프로젝트를 새로 시작한다면 [첫날 체크리스트](docs/ue-day1-checklist.md)를 보세요.

## GameDevHub와 GameAssetHub

이 키트는 프로젝트에 파일을 넣는 도구이고, 두 허브는 작업하면서 열어 보는 별도 프로그램입니다. 허브는 키트 없이도 쓸 수 있습니다.

| | 쓰임새 | 키트가 하는 일 |
| --- | --- | --- |
| [GameDevHub](https://github.com/SoftHamzzi/GameDevHub) | 답을 기다리는 질문, 실패한 확인, 계획, 에이전트 역할을 보는 대시보드 | 최신 릴리스를 받고, 폴더를 찾을 수 있게 `gamedevhub.json`을 만듭니다 |
| [GameAssetHub](https://github.com/SoftHamzzi/GameAssetHub) | 모델, 이미지, 소리를 살펴보고 검수하는 도구 | 최신 릴리스를 받고, MCP로 AI 도구에 연결합니다 |

둘 다 Git이 무시하는 `.hub/vendor/`에 들어갑니다. 설치를 다시 실행하면 새 릴리스로 바뀝니다.

이 설치 도구는 원래 GameDevHub 저장소에 있었습니다. 그때 설치한 프로젝트라면 [직접 지울 파일](BOOTSTRAP.md#1-choose-what-to-install)을 확인하세요.

## 엔진과 AI 도구

| 엔진 | AI 도구 |
| --- | --- |
| [Unreal Engine](engines/unreal/adapter.md) · C++와 에디터 Python | [omp](harness/omp/README.md) · [Claude Code](harness/claude-code/README.md) |
| [Unity](engines/unity/adapter.md) · C# | [Codex](harness/codex/README.md) · [Mixdog](harness/mixdog/README.md) |
| [Godot](engines/godot/adapter.md) · GDScript와 C# 안내 | 네 하네스 모두 세 엔진과 함께 사용 가능 |

omp와 Claude Code에는 프로젝트 안에 MCP 설정을 등록합니다. Codex와 Mixdog는 설정만으로 하위 에이전트의 MCP 사용을 막을 수 없어, 메인 에이전트만 쓸 설정 조각을 따로 만듭니다. 자세한 내용은 [권한 안내](BOOTSTRAP.md#4-connect-live-tools)에 있습니다.

에이전트가 읽는 파일은 영어이고, `core/`, `engines/`, `docs/install/`의 안내 문서는 대부분 한국어입니다.

## 안전장치

- **결정은 사람이 합니다.** 기획 승인, 에디터 시작과 종료, 출시는 나와 메인 에이전트가 맡습니다. 계획에는 QA가 확인할 것과 사람이 직접 볼 것을 나누어 적습니다.
- **필요한 권한만 줍니다.** AI 도구가 지원하면 역할마다 쓸 수 있는 도구와 서버를 정해 둡니다. MCP 권한이 하위 에이전트에게 넘어가는 세션에서는 작업을 위임하지 마세요.
- **실수를 일찍 찾습니다.** 늘어나는 헤더 의존, 새 `friend` 선언, 등록되지 않은 런타임 에셋 경로, 번호로 된 Content 폴더를 스크립트로 검사합니다. 언리얼 생성기의 `-AgentMode`는 격리한 사본에서만 쓰세요.
- **내 컴퓨터에서 동작합니다.** 대시보드와 에셋 허브는 내 컴퓨터에서 실행됩니다. 설치 도구는 에디터를 켜거나, AI 도구의 전역 설정을 바꾸거나, Git에 스테이징하거나 커밋하지 않습니다. 만든 파일을 공유하기 전에, 특히 내 컴퓨터 경로가 든 파일을 확인하세요.

## 폴더

| 경로 | 내용 |
| --- | --- |
| [`core/`](core/) | 작업 흐름, 스킬, 규칙, 역할, 아트·오디오 지침과 파괴적 명령 가드 |
| [`engines/`](engines/) | 엔진 어댑터, 코드 규칙과 도구 |
| [`harness/`](harness/) | 네 하네스 설치기와 전용 설정 |
| [`templates/project/`](templates/project/) | 프로젝트 규칙, 현황, 기획, 계획과 아트 양식 |
| [`tools/`](tools/) | 렌더러, 구조·위생 검사와 테스트 |
| [`docs/`](docs/) | 설치와 작업 안전장치 안내 |
| [`examples/`](examples/) | 설정값 예시와 작은 가상 프로젝트 |

키트 자체 테스트는 [verification.md](docs/verification.md)에 있습니다.

## 라이선스

[GNU AGPL v3.0](LICENSE) · © 2026 SoftHamzzi
