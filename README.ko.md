<div align="center">

<img src="docs/icon.png" width="112" alt="GameDevKit 아이콘: 초록 바탕의 흰 공구함">

# GameDevKit

**결정은 내가 하고 작업은 AI 에이전트가 하게 해 주는 파일 묶음입니다.**

이미 있는 언리얼, 유니티, 고도 프로젝트에 에이전트 역할, 규칙, 계획부터 QA까지의 작업 흐름, 문서 양식을 넣어 줍니다.

[English](README.md) · **한국어**

[설치](#설치) · [두 허브와의 관계](#gamedevhub와-gameassethub) · [엔진과 AI 도구](#엔진과-ai-도구) · [안전장치](#안전장치) · [폴더](#폴더) · [변경 기록](CHANGELOG.md)

[![AGPL-3.0 라이선스](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)](LICENSE)
[![Python 3.11 이상](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](https://www.python.org/downloads/)

</div>

## 설치

이 저장소는 파일 묶음입니다. 설치하고 업데이트하는 곳은 **GameDevHub**입니다.

1. [GameDevHub](https://github.com/SoftHamzzi/GameDevHub)를 받아 내 프로젝트를 엽니다.
2. **세팅** 화면을 엽니다. 엔진과 AI 도구를 스스로 찾고, 쓰기 전에 무엇이 바뀌는지 먼저 보여 줍니다.
3. 나중에도 같은 화면을 보면 됩니다. 키트 새 버전이 나오면 버튼 하나로 프로젝트를 업데이트합니다.

내가 고친 파일은 그대로 둡니다. 나와 키트가 모두 고친 파일은 어느 쪽을 쓸지 물어봅니다. 마지막 변경은 되돌릴 수 있습니다.

**Python 3.11 이상**과 **Git**, 그리고 엔진에서 이미 만든 게임 프로젝트가 필요합니다.

### 명령으로 하기

화면 없이 같은 일을 합니다.

```sh
git clone https://github.com/SoftHamzzi/GameDevKit.git
cd GameDevKit
python setup.py --project "/path/to/game"
```

업데이트할 때는 여기서 `git pull`을 하고 같은 명령을 다시 실행합니다. 옵션 없이 `python setup.py`만 실행하면 폴더를 물어봅니다. 윈도우에서는 `bootstrap.ps1`이 Python을 찾아 주고, 옵션은 같습니다.

| 옵션 | 하는 일 |
| --- | --- |
| `--plan` | 무엇이 바뀌는지 보여 주기만 하고 쓰지 않습니다 |
| `--take 경로` | 나와 키트가 모두 고친 파일을 키트 것으로 바꿉니다 |
| `--undo` | 마지막 변경을 되돌립니다 |
| `--on`, `--off` | 기능을 넣거나 뺍니다: `art`, `audio`, `lfs`, `asset-hub`, `dashboard`, `multi-account` |
| `--harness` | 쓰는 AI 도구: `omp`, `claude-code`, `codex`, `mixdog`. 빼면 스스로 찾습니다 |
| `--values` | 이름과 경로를 JSON 파일에서 읽습니다. [PLACEHOLDERS.md](PLACEHOLDERS.md) 참고 |
| `--own-values` | 프로젝트에 딸려 온 `.hub/values.json`의 이름, 경로, 명령을 씁니다. 먼저 목록을 보여 줍니다 |
| `--asset-hub-dir` | 이미 있는 GameAssetHub 폴더를 GameDevHub에서만 씁니다. AI 도구에는 내 폴더에 있는 것만 연결합니다. 다시 그것을 쓰려면 `~/.gamedevhub/tools/GameAssetHub`를 적으세요. 프로젝트 파일에만 적힌 폴더는 저절로 쓰지 않습니다 |
| `--update-tools` | 내 폴더의 GameAssetHub와 GameDevHub만 업데이트합니다 |
| `--state 폴더` | 두 허브, 무엇을 썼는지, `--undo`용 사본을 두는 내 폴더. 빼면 `~/.gamedevhub`입니다 |
| `--fetch never` | 네트워크를 쓰지 않습니다 |

AI 에이전트에게 맡겨도 됩니다. 모든 단계가 적힌 [BOOTSTRAP.md](BOOTSTRAP.md)를 따라 달라고 하세요. 엔진과 Blender, 소리 도구 설치는 [설치 안내](docs/install/README.md)에 있습니다. 언리얼 프로젝트를 새로 시작한다면 [첫날 체크리스트](docs/ue-day1-checklist.md)를 보세요.

## GameDevHub와 GameAssetHub

이 키트는 프로젝트에 들어가는 파일이고, 두 허브는 작업하면서 열어 보는 프로그램입니다. 허브는 키트 없이도 쓸 수 있습니다.

| | 쓰임새 | 키트와의 관계 |
| --- | --- | --- |
| [GameDevHub](https://github.com/SoftHamzzi/GameDevHub) | 답을 기다리는 질문, 확인 결과, 계획, 에이전트 역할을 보는 곳 | 세팅 화면에서 키트를 설치하고 업데이트합니다. 키트는 폴더를 찾을 수 있게 `gamedevhub.json`을 만듭니다 |
| [GameAssetHub](https://github.com/SoftHamzzi/GameAssetHub) | 모델, 이미지, 소리를 살펴보고 검수하는 도구 | 키트가 프로젝트 밖의 내 폴더에 받고, MCP로 AI 도구에 연결합니다. omp에는 허브의 확장도 넣어서, 답이 입력 중인 글을 건드리지 않고 실행 중인 세션에 전달됩니다(GameAssetHub 1.7) |

**ArtHarness**는 따로 있는, 골라 쓰는 아트 디렉션 스킬이고 아직 시험판입니다: [ArtHarness](https://github.com/SoftHamzzi/ArtHarness). 키트는 설치하지 않습니다. GameDevHub 세팅 화면의 ArtHarness 칸에서 설치하세요. 허브 없이 쓴다면 ArtHarness README를 따르세요. 설치하면 아트 작업은 그 스킬의 여섯 정지점이 앞서고 키트의 아트 문서는 만드는 방법의 세부가 됩니다. 설치하지 않으면 달라지는 것이 없습니다.

이 키트는 원래 GameDevHub 저장소에 있었습니다. 그때 설치한 프로젝트라면 [직접 지울 파일](BOOTSTRAP.md#1-choose-what-to-install)을 확인하세요.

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
