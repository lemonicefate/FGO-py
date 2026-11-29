"""One controller process per local user, shared by updated entrypoints."""
import os
from pathlib import Path


def state_dir():
    return Path(os.environ.get('LOCALAPPDATA') or os.environ.get('XDG_STATE_HOME')
                or Path.home() / '.local' / 'state') / 'FGO-py'


def acquire(path=None):
    path = Path(path) if path is not None else state_dir() / 'controller.lock'
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open('a+b')
    handle.seek(0)
    try:
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise RuntimeError('Another FGO-py controller is running') from None
    return handle
