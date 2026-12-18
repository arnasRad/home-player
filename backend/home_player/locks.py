import errno
import os

if os.name == "nt":
    import msvcrt
else:
    import fcntl


def try_lock(path):
    """Return an open file holding the lock, or None if another process owns it."""
    lock = path.open("a+b")
    try:
        if os.name == "nt":
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as error:
        lock.close()
        if error.errno in (errno.EACCES, errno.EAGAIN):
            return None
        raise
    return lock
