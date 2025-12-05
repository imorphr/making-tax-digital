frappe.provide("making_tax_digital.UrlToIpResolver");

making_tax_digital.UrlToIpResolver = class {
    /**
     * Utility class to resolve the public IP address of a hostname using
     * Google's DNS-over-HTTPS API (https://dns.google/resolve).
     * 
     * Why this class is needed:
     * -------------------------
     * Browsers cannot directly perform low-level DNS A-record lookups.
     * They rely on OS networking APIs, which are not exposed to JavaScript.
     * Therefore, to resolve a hostname to its public IP from browser JS,
     * we must use a third-party DNS API service such as Google DNS-over-HTTPS.
     * 
     * Features:
     * ---------
     * - Performs DNS "A" record lookup using Google DNS JSON API.
     * - Caches the IP for 15 minutes to avoid unnecessary API calls.
     * - Retries API call up to 3 times.
     * - Never throws errors — returns:
     *      • Fresh IP if resolved
     *      • Cached IP if API fails
     *      • null if nothing can be resolved
     * - All methods & variables are static, so the class behaves like a singleton.
     */

    static API_URL = "https://dns.google/resolve";
    static CACHE_TTL = 15 * 60 * 1000; // 15 minutes in ms

    // class-level cache
    static _cachedIp = null;
    static _cachedTimestamp = null;

    // --------------------------------------------------------------

    static async resolvePublicIP(hostname) {
        /**
         * Returns the resolved public IP from cache or fresh lookup.
         */
        if (this._cachedIp && this._cachedTimestamp) {
            const age = Date.now() - this._cachedTimestamp;
            if (age < this.CACHE_TTL) {
                console.log("##### Using cached DNS IP:", this._cachedIp);
                return this._cachedIp;
            }
        }

        const freshIp = await this._fetchWithRetry(hostname);

        if (freshIp) {
            this._cachedIp = freshIp;
            this._cachedTimestamp = Date.now();
            return freshIp;
        }

        // If API failed → return stale cache if available
        return this._cachedIp;
    }

    // --------------------------------------------------------------

    static async _fetchWithRetry(hostname) {
        /**
         * Try DNS lookup 3 times.
         * Never throws.
         */
        for (let attempt = 1; attempt <= 3; attempt++) {
            try {
                const url = `${this.API_URL}?name=${encodeURIComponent(hostname)}&type=A`;
                const resp = await fetch(url, { method: "GET" });

                if (!resp.ok) continue;

                const data = await resp.json();

                if (data.Answer && data.Answer.length > 0) {
                    const firstARecord = data.Answer.find(a => a.type === 1);
                    if (firstARecord) return firstARecord.data;
                }
            } catch (e) {
                // Ignore errors silently
            }
        }

        return null;
    }
}