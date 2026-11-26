"""게임 모드 스택을 관리한다.

모드 스택은 pushdown automaton 패턴이다(Nystrom, Game Programming Patterns, State 장).
진입과 이탈은 해당 모드에 알리고, 실행 중인 메서드가 끝나도록 전환은 프레임 끝에 적용한다.
"""

import sdl2 as s


_stack = []
_pending = []
_quit_requested = False


def current_mode():
    return _stack[-1] if _stack else None


def change_mode(mode):
    _pending.append(('change', mode))


def push_mode(mode):
    _pending.append(('push', mode))


def pop_mode():
    _pending.append(('pop', None))


def has_pending():
    return bool(_pending)


def _exit_top():
    try:
        _stack[-1].exit()
    finally:
        _stack.pop()


def apply_pending():
    """전환 요청과 생명주기 메서드가 추가한 요청을 순서대로 처리한다."""
    applied = bool(_pending)
    while _pending:
        action, mode = _pending.pop(0)
        if action == 'pop':
            if _stack:
                _exit_top()
            if _stack:
                _stack[-1].resume()
            else:
                request_quit()
            continue
        if action == 'change':
            while _stack:
                _exit_top()
        elif _stack:
            _stack[-1].pause()
        _stack.append(mode)
        mode.enter()
    return applied


def request_quit():
    global _quit_requested
    _quit_requested = True


def running():
    return not _quit_requested and bool(_stack)


def shutdown():
    global _quit_requested
    error = None
    try:
        while _stack:
            try:
                _exit_top()
            except Exception as exc:
                if error is None:
                    error = exc
    finally:
        _pending.clear()
        _quit_requested = False
    if error is not None:
        raise error


def handle_events(events):
    if any(event.type == s.SDL_QUIT for event in events):
        request_quit()
        return
    mode = current_mode()
    if mode is not None:
        mode.handle_events(events)
