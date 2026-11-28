"""A logging handler that writes one file per day: logs/2026-11-29.log.

It never renames files (unlike TimedRotatingFileHandler), so it works on
Windows even though runserver's auto-reloader keeps two processes open.
Files older than `keep_days` are deleted when a new day's file starts.
"""
import logging
from datetime import date, timedelta
from pathlib import Path


class DailyFileHandler(logging.Handler):

    def __init__(self, directory, keep_days=30, encoding='utf-8'):
        super().__init__()
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.keep_days = keep_days
        self.encoding = encoding
        self._date = None
        self._stream = None

    def emit(self, record):
        try:
            today = date.today().isoformat()
            if today != self._date:
                self._open(today)
            self._stream.write(self.format(record) + '\n')
            self._stream.flush()
        except Exception:
            self.handleError(record)

    def _open(self, today):
        if self._stream:
            self._stream.close()
        self._stream = open(self.directory / f'{today}.log', 'a', encoding=self.encoding)
        self._date = today
        self._delete_old_files()

    def _delete_old_files(self):
        if not self.keep_days:
            return
        cutoff = (date.today() - timedelta(days=self.keep_days)).isoformat()
        for f in self.directory.glob('????-??-??.log'):
            if f.stem < cutoff:
                try:
                    f.unlink()
                except OSError:
                    pass

    def close(self):
        self.acquire()
        try:
            if self._stream:
                self._stream.close()
                self._stream = None
        finally:
            self.release()
        super().close()
