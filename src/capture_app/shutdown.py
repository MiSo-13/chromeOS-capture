"""IDE Stop 및 터미널 종료 신호를 Qt 이벤트 루프에서 처리합니다."""

import signal

from PyQt6.QtCore import QTimer


class SignalShutdown:
    def __init__(self, callback):
        self.callback = callback
        self.requested = None
        self.previous = {}
        self.timer = QTimer()
        # 캡처 폴더를 설정하지 않아도 Python 신호 핸들러가 실행되게 합니다.
        self.timer.setInterval(150)
        self.timer.timeout.connect(self._poll)

    def _request(self, signum, _frame):
        self.requested = signum

    def _poll(self):
        if self.requested is not None:
            self.timer.stop()
            self.callback(self.requested)

    def __enter__(self):
        for sig in (signal.SIGINT, signal.SIGTERM):
            self.previous[sig] = signal.signal(sig, self._request)
        self.timer.start()
        return self

    def __exit__(self, *_args):
        self.timer.stop()
        for sig, handler in self.previous.items():
            signal.signal(sig, handler)
        self.previous.clear()
