// your_app/public/js/mtd_utils.js

class MTDUtils {
  static getLocalTimezoneOffset() {
    const now = new Date();
    const offsetMinutes = now.getTimezoneOffset();
    const sign = offsetMinutes > 0 ? "-" : "+";
    const absOffsetMinutes = Math.abs(offsetMinutes);
    const hours = String(Math.floor(absOffsetMinutes / 60)).padStart(2, '0');
    const minutes = String(absOffsetMinutes % 60).padStart(2, '0');
    return `UTC${sign}${hours}:${minutes}`;
  }

  static getCookie(name) {
    const match = document.cookie.match(new RegExp('(^| )' + name + '=([^;]+)'));
    return match ? decodeURIComponent(match[2]) : null;
  }

  static setCookie(name, value) {
    const expires = new Date();
    expires.setFullYear(expires.getFullYear() + 20);
    document.cookie = `${name}=${encodeURIComponent(value)}; expires=${expires.toUTCString()}; path=/; SameSite=Lax`;
  }

  static generateUUID() {
    return crypto.randomUUID();
  }
}

// Make it accessible globally (optional but usually needed in Frappe context)
//TODO: Understand frappe bundling and change this to module import export instead of
//attaching it to window.
window.MTDUtils = MTDUtils;
