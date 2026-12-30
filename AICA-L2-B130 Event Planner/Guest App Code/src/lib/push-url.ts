/**
 * Only real phone push services are accepted as a notification address. Without this check a guest could
 * register any web address and make the server send requests to it.
 */
export function isPushServiceUrl(value: string): boolean {
  try {
    const url = new URL(value);
    return (
      url.protocol === "https:" &&
      url.port === "" &&
      url.username === "" &&
      /(^|\.)(googleapis\.com|push\.services\.mozilla\.com|push\.apple\.com|notify\.windows\.com)$/.test(url.hostname)
    );
  } catch {
    return false;
  }
}