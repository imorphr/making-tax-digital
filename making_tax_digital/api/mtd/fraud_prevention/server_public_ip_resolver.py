import time
import requests

from making_tax_digital.mtd_logger import get_mtd_logger


class ServerPublicIPResolver:
    """
    Utility class to determine the public IP address of the server on which
    the Frappe service is running.

    Why this class is needed:
    -------------------------
    When Frappe/Bench is running inside Docker, virtual machines, or cloud
    environments, there is **no direct or reliable way** to obtain the server's
    actual public IP address from within the container itself. The container
    only sees internal bridge network IPs (e.g., 172.x.x.x or 10.x.x.x), which
    are not usable as public-facing addresses.

    Because of this limitation, a third-party external service 
    (https://api.ipify.org?format=json) is used to determine the server’s
    outward-facing public IP. The external service sees the request coming from
    outside the container and returns the true public IP.

    Features:
    ---------
    - Uses a lightweight external API to resolve the public IP.
    - The result is cached at the class level so all callers share the value.
    - Cache validity: 15 minutes.
    - If the cache expires, the class attempts to refresh the IP.
    - API calls are retried up to 3 times.
    - The class never raises exceptions to the caller.
    - If all retries fail:
        * The method returns the last cached value, even if it is older
          than 15 minutes.
        * If no cached value exists yet, the method returns None.

    This class uses only class-level variables and classmethods, making its
    behavior logically equivalent to a singleton without needing to instantiate
    any object.
    """

    API_URL = "https://api64.ipify.org?format=json"
    CACHE_TTL = 15 * 60  # 15 minutes

    # class-level cache
    _cached_ip = None
    _cached_timestamp = None

    # --------------------------------------------------------------

    @classmethod
    def get_public_ip(cls):
        """
        Returns the cached/updated public IP.
        """

        if cls._cached_ip is not None and cls._cached_timestamp is not None:
            if (time.time() - cls._cached_timestamp) < cls.CACHE_TTL:
                get_mtd_logger().info(f"ServerPublicIPResolver: Using cached public IP: {cls._cached_ip}")
                return cls._cached_ip  # fresh cache

        # cache expired → try refreshing
        fresh_ip = cls._fetch_ip_with_retry()

        if fresh_ip:
            cls._cached_ip = fresh_ip
            cls._cached_timestamp = time.time()
            return fresh_ip

        # API failed → return stale cache if exists
        return cls._cached_ip

    # --------------------------------------------------------------

    @classmethod
    def _fetch_ip_with_retry(cls):
        """
        Attempts to get IP 3 times.
        Never raises exceptions.
        """
        for _ in range(3):
            try:
                resp = requests.get(cls.API_URL, timeout=3)
                if resp.status_code == 200:
                    data = resp.json()
                    return data.get("ip")
            except Exception:
                pass

        return None
