import time
import random
import requests
import ssl
from tenacity import retry, stop_after_attempt, wait_exponential
from utils.logger import log
from config import MIN_REQUEST_INTERVAL, MAX_RETRIES, RETRY_BACKOFF_FACTOR, RETRY_MAX_DELAY, REQUEST_TIMEOUT


def is_network_error(exc):
    if isinstance(exc, requests.RequestException):
        return True
    if isinstance(exc, (OSError, ConnectionError, TimeoutError, BrokenPipeError)):
        return True
    try:
        from urllib3.exceptions import HTTPError as Urllib3HTTPError
        if isinstance(exc, Urllib3HTTPError):
            return True
    except ImportError:
        pass
    try:
        from ssl import SSLError as SSLSSLError
        if isinstance(exc, SSLSSLError):
            return True
    except ImportError:
        pass
    msg = str(exc).lower()
    return any(kw in msg for kw in (
        "ssl", "timeout", "connection", "connect",
        "readtimeout", "read timed out", "connectionerror",
        "name or service not known", "getaddrinfo",
    ))


def is_connection_reset(exc):
    if isinstance(exc, (ConnectionResetError, BrokenPipeError, ConnectionAbortedError)):
        return True
    try:
        from urllib3.exceptions import ProtocolError
        if isinstance(exc, ProtocolError):
            return True
    except ImportError:
        pass
    args = getattr(exc, 'args', ())
    for arg in args:
        if isinstance(arg, (ConnectionResetError, BrokenPipeError, ConnectionAbortedError)):
            return True
    msg = str(exc).lower()
    return any(kw in msg for kw in (
        "connection reset by peer", "connection aborted",
        "broken pipe", "reset by peer",
    ))


def is_ssl_error(exc):
    if isinstance(exc, ssl.SSLError):
        return True
    try:
        from urllib3.exceptions import SSLError as UrlSSL
        if isinstance(exc, UrlSSL):
            return True
    except ImportError:
        pass
    args = getattr(exc, 'args', ())
    for arg in args:
        if isinstance(arg, ssl.SSLError):
            return True
        try:
            from urllib3.exceptions import SSLError as UrlSSL
            if isinstance(arg, UrlSSL):
                return True
        except ImportError:
            pass
    msg = str(exc).lower()
    return any(kw in msg for kw in (
        "ssl", "record_layer_failure", "certificate verify failed",
        "sslerror", "ssl error",
    ))


def extract_error_message(exc):
    try:
        from urllib3.exceptions import MaxRetryError
        if isinstance(exc, MaxRetryError):
            cause = getattr(exc, 'reason', None) or exc
            if isinstance(cause, Exception) and not isinstance(cause, MaxRetryError):
                return extract_error_message(cause)
            msg = str(exc).split('(Caused by')[-1].strip(' )')
            return f"MaxRetryError: {msg}" if msg else f"MaxRetryError: {exc}"
    except ImportError:
        pass
    args = getattr(exc, 'args', ())
    for arg in reversed(args):
        if isinstance(arg, Exception) and not isinstance(arg, type(exc)):
            return extract_error_message(arg)
    for arg in args:
        if isinstance(arg, Exception):
            clean_msg = str(arg).replace('\n', ' ').strip()
            return f"{type(arg).__name__}: {clean_msg}"
    if isinstance(exc, requests.ConnectionError):
        inner = getattr(exc, 'args', ())
        for arg in inner:
            if isinstance(arg, Exception):
                return extract_error_message(arg)
    msg = str(exc).replace('\n', ' ').strip()
    if len(msg) > 200:
        msg = msg[:200] + '...'
    return f"{type(exc).__name__}: {msg}"


NETWORK_RETRY_EXCEPTIONS = (
    requests.RequestException,
    ValueError,
    KeyError,
    OSError,
    ConnectionError,
    TimeoutError,
    BrokenPipeError,
)

RETRY_DECORATOR = retry(
    stop=stop_after_attempt(MAX_RETRIES),
    wait=wait_exponential(multiplier=RETRY_BACKOFF_FACTOR, max=RETRY_MAX_DELAY),
    retry=lambda exc: isinstance(exc, NETWORK_RETRY_EXCEPTIONS) and not is_ssl_error(exc) and not is_connection_reset(exc),
)

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
]


class AdaptiveRateLimiter:
    def __init__(self, base_interval=None, max_interval=30):
        self.base_interval = base_interval if base_interval is not None else MIN_REQUEST_INTERVAL
        self.max_interval = max_interval
        self._last_request_time = 0
        self._consecutive_failures = 0
        self._cooldown_until = 0

    @property
    def current_interval(self):
        if self._consecutive_failures == 0:
            return self.base_interval
        backoff = min(
            self.base_interval * (2 ** self._consecutive_failures),
            self.max_interval,
        )
        return backoff

    def wait(self):
        now = time.time()

        if now < self._cooldown_until:
            remaining = self._cooldown_until - now
            time.sleep(remaining)
            now = time.time()

        elapsed = now - self._last_request_time
        interval = self.current_interval
        if elapsed < interval:
            jitter = random.uniform(0, interval * 0.5)
            sleep_time = interval - elapsed + jitter
            time.sleep(sleep_time)
        self._last_request_time = time.time()

    def report_success(self):
        if self._consecutive_failures > 0:
            self._consecutive_failures = max(0, self._consecutive_failures - 1)

    def report_failure(self):
        self._consecutive_failures = min(self._consecutive_failures + 1, 8)
        log.debug(f"自适应限速: 连续失败 {self._consecutive_failures} 次，间隔 {self.current_interval:.1f}s")

    def apply_connection_reset_cooldown(self):
        seconds = random.uniform(3, 10)
        self._cooldown_until = time.time() + seconds
        self._consecutive_failures = min(self._consecutive_failures + 3, 8)
        log.warning(f"连接重置冷却 {seconds:.1f}s（失败计数: {self._consecutive_failures}）")

    def apply_rate_limit_cooldown(self, seconds=None):
        if seconds is None:
            seconds = random.uniform(5, 15)
        self._cooldown_until = time.time() + seconds
        self._consecutive_failures = min(self._consecutive_failures + 2, 8)
        log.warning(f"触发限流防护，冷却 {seconds:.1f}s（失败计数: {self._consecutive_failures}）")


class CircuitBreaker:
    def __init__(self, name="unknown", failure_threshold=2, cooldown_seconds=300):
        self.name = name
        self.failure_threshold = failure_threshold
        self.cooldown_seconds = cooldown_seconds
        self._failure_count = 0
        self._open_until = 0
        self._state = "closed"

    @property
    def is_open(self):
        if self._state == "closed":
            return False
        if self._state == "open":
            if time.time() >= self._open_until:
                self._state = "half_open"
                log.info(f"熔断器 [{self.name}] 进入半开状态，尝试恢复")
                return False
            return True
        return False

    def report_success(self):
        if self._state in ("open", "half_open"):
            log.info(f"熔断器 [{self.name}] 恢复关闭（请求成功）")
        self._state = "closed"
        self._failure_count = 0
        self._open_until = 0

    def report_failure(self):
        self._failure_count += 1
        if self._failure_count >= self.failure_threshold:
            self._state = "open"
            self._open_until = time.time() + self.cooldown_seconds
            log.warning(f"熔断器 [{self.name}] 熔断开启（连续失败 {self._failure_count} 次），冷却 {self.cooldown_seconds}s")


class BaseFetcher:
    def __init__(self, source_name="unknown"):
        self.source_name = source_name
        self.rate_limiter = AdaptiveRateLimiter()
        self._init_session()

    def _init_session(self):
        self.session = requests.Session()
        # 显式启用 SSL 证书验证，防止中间人攻击
        self.session.verify = True
        adapter = requests.adapters.HTTPAdapter(
            pool_connections=4,
            pool_maxsize=10,
            max_retries=0,
            pool_block=False,
        )
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)
        ua = random.choice(USER_AGENTS)
        self.session.headers.update({
            "User-Agent": ua,
            "Accept": "*/*",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Accept-Encoding": "gzip, deflate",
            "Referer": "https://www.eastmoney.com/",
        })

    def refresh_session(self):
        try:
            self.session.close()
        except Exception:
            pass
        self._init_session()
        log.debug(f"[{self.source_name}] Session已刷新")

    @staticmethod
    def unwrap_error(e):
        try:
            from tenacity import RetryError
            if isinstance(e, RetryError):
                original = e.last_attempt.exception() if e.last_attempt else e
                return original or e
        except ImportError:
            pass
        return e

    @RETRY_DECORATOR
    def _request_with_retry(self, url, params=None, headers=None, timeout=None):
        if timeout is None:
            timeout = REQUEST_TIMEOUT
        self.rate_limiter.wait()
        log.debug(f"[{self.source_name}] 请求: {url}")
        try:
            resp = self.session.get(url, params=params, headers=headers, timeout=timeout)
            resp.raise_for_status()
            if not resp.text or resp.text.strip() == "":
                raise ValueError(f"空响应: {url}")
            self.rate_limiter.report_success()
            return resp
        except requests.HTTPError as e:
            status_code = e.response.status_code if e.response is not None else 0
            if status_code == 429:
                self.rate_limiter.apply_rate_limit_cooldown()
            else:
                self.rate_limiter.report_failure()
            raise e
        except Exception as e:
            if is_ssl_error(e):
                self.rate_limiter.report_failure()
                self.refresh_session()
                raise
            if is_connection_reset(e):
                self.rate_limiter.apply_connection_reset_cooldown()
            else:
                self.rate_limiter.report_failure()
            self.refresh_session()
            raise

    def get(self, url, params=None, headers=None, timeout=None):
        return self._request_with_retry(url, params=params, headers=headers, timeout=timeout)

    @RETRY_DECORATOR
    def _post_with_retry(self, url, data=None, json_data=None, headers=None, timeout=None):
        if timeout is None:
            timeout = REQUEST_TIMEOUT
        self.rate_limiter.wait()
        log.debug(f"[{self.source_name}] POST: {url}")
        try:
            resp = self.session.post(url, data=data, json=json_data, headers=headers, timeout=timeout)
            resp.raise_for_status()
            self.rate_limiter.report_success()
            return resp
        except requests.HTTPError as e:
            status_code = e.response.status_code if e.response is not None else 0
            if status_code == 429:
                self.rate_limiter.apply_rate_limit_cooldown()
            else:
                self.rate_limiter.report_failure()
            raise e
        except Exception as e:
            if is_connection_reset(e):
                self.rate_limiter.apply_connection_reset_cooldown()
            else:
                self.rate_limiter.report_failure()
            self.refresh_session()
            raise

    def post(self, url, data=None, json_data=None, headers=None, timeout=None):
        return self._post_with_retry(url, data, json_data, headers, timeout)