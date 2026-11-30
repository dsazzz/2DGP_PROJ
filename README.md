# Gleam

Python 3.9 / pico2d 기반 횡스크롤 플랫폼 게임. LDtk에서 편집한 레벨을 직접 읽는다.

```powershell
.\.venv\Scripts\python.exe -m game
```

처음 설치할 때는 Python 3.9로 가상환경을 만들고 `pip install -r requirements.txt`를 실행한다.
게임은 작업 디렉터리와 관계없이 프로젝트 안의 리소스를 읽는다.

- 실행: [main.py](game/main.py)
- 편집할 맵: [gleam.ldtk](art/levels/gleam.ldtk)
- 현재 구현·남은 일: [state.md](docs/state.md)
- 구조·코드 규약: [architecture.md](docs/architecture.md)
- 조작·프레임·전환 검증: [debug.md](docs/debug.md)
- LDtk 좌표·배치·필드: [ldtk.md](docs/ldtk.md)

논리 화면과 기본 창은 960×540, 전체화면은 1920×1080이다. 물리는 60Hz 고정이며 화면 출력 목표는 144FPS다.
게임 시작 시 여우가 눈을 뜬 화면에서 첫 맵을 준비하고 바로 플레이 화면을 그린다.
방향키로 이동·대시 방향 선택, Space로 점프, 왼쪽 또는 오른쪽 Shift로 대시한다. 흡수원에 닿을 때 대시를 다시 입력하면 흡수한다.
R은 체크포인트 재시작, Shift+R은 레벨 처음부터, P/Esc는 일시정지·재개다. 레벨 3에서 Tab은 관찰과 플레이를 전환한다.

패키징 진입점은 `game/main.py`다. 폴더 구조를 유지해서 `art/environment`, `art/levels`, `art/player`, `art/previews/ldtk`, `sound`를 포함한다.
빌드에 SDL2 DLL과 pico2d의 `data/ConsolaMalgun.ttf`, `game/vfx`의 라이선스와 고지 파일을 포함한다.
패키징한 실행 파일의 설정은 Windows의 `%LOCALAPPDATA%/Gleam/settings.json`에 저장한다.

코드는 [game/](game/), 리소스는 [art/](art/)에 둔다.
개발 검사·도구와 제작 원본은 로컬 `.local/archive/pre-release/`에 보관한다.
