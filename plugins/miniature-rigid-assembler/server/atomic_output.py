"""Portable, no-clobber promotion of a validated .blend staged on the same volume.

Do not remove pre-existing destination paths even when a create attempt fails.
"""
import os
from pathlib import Path
import shutil


def promote_new(stage, destination):
    stage, destination = Path(stage), Path(destination)
    if not stage.is_file():
        raise FileNotFoundError('Validated stage not found: ' + str(stage))
    if stage.parent.resolve() != destination.parent.resolve():
        raise ValueError('Staging and destination must share a directory')
    try:
        os.link(stage, destination)
    except FileExistsError:
        raise
    except (OSError, NotImplementedError):
        created = False
        try:
            with destination.open('xb') as out:
                created = True
                with stage.open('rb') as inp:
                    shutil.copyfileobj(inp, out, 1024 * 1024)
                out.flush(); os.fsync(out.fileno())
        except BaseException:
            if created:
                destination.unlink(missing_ok=True)
            raise
    stage.unlink()
    return str(destination)
