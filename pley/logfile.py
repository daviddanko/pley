"""One log file that keeps only the last N days of lines.

Every line the formatter writes starts with "YYYY-MM-DD HH:MM:SS". Once a day
(at startup, then on the first record after each midnight) the file is
rewritten without the lines older than the retention. Lines that carry no
timestamp, such as traceback lines, go with the timestamped line above them.
"""
import datetime
import logging
import os


class PruningFileHandler(logging.FileHandler):
    def __init__(self, filename, retention_days=30, encoding="utf-8"):
        self.retention_days = retention_days
        self._pruned_on = None
        super().__init__(filename, mode="a", encoding=encoding)
        self.prune()

    def emit(self, record):
        if datetime.date.today() != self._pruned_on:
            self.prune()
        super().emit(record)

    def prune(self):
        today = datetime.date.today()
        self._pruned_on = today
        cutoff = (today - datetime.timedelta(days=self.retention_days)).isoformat()
        self.acquire()
        try:
            try:
                with open(self.baseFilename, encoding=self.encoding, errors="replace") as f:
                    lines = f.readlines()
            except FileNotFoundError:
                return
            kept, keep = [], True
            for line in lines:
                stamp = line[:10]
                if len(stamp) == 10 and stamp[4] == "-" and stamp[7] == "-" and stamp[:4].isdigit():
                    keep = stamp >= cutoff
                if keep:
                    kept.append(line)
            if len(kept) == len(lines):
                return
            if self.stream:
                self.stream.close()
                self.stream = None
            tmp = self.baseFilename + ".tmp"
            with open(tmp, "w", encoding=self.encoding) as f:
                f.writelines(kept)
            os.replace(tmp, self.baseFilename)
            # FileHandler reopens the file on the next emit.
        except OSError:
            pass
        finally:
            self.release()
