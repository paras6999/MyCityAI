export interface Position {
  lat: number
  lng: number
  accuracyM: number
}

/** Stop waiting once the fix is this good (metres). The backend accepts up to 30 m. */
const GOOD_ENOUGH_M = 20

/**
 * Current device position with the best accuracy we can get: keeps listening (GPS warms up,
 * the first fix is often Wi-Fi based and 100 m off) until the accuracy is ≤ 20 m or the
 * timeout, then returns the best fix seen. Null if the user refused or there was no fix.
 * Browsers only allow this on HTTPS (or localhost).
 */
export function currentPosition(timeoutMs = 15000): Promise<Position | null> {
  if (!('geolocation' in navigator)) return Promise.resolve(null)
  return new Promise((resolve) => {
    let best: Position | null = null
    let watchId = 0
    const finish = () => {
      navigator.geolocation.clearWatch(watchId)
      clearTimeout(timer)
      resolve(best)
    }
    const timer = setTimeout(finish, timeoutMs)
    watchId = navigator.geolocation.watchPosition(
      ({ coords }) => {
        if (!best || coords.accuracy < best.accuracyM) {
          best = { lat: coords.latitude, lng: coords.longitude, accuracyM: coords.accuracy }
        }
        if (coords.accuracy <= GOOD_ENOUGH_M) finish()
      },
      (error) => {
        if (error.code === error.PERMISSION_DENIED) finish()
      },
      { enableHighAccuracy: true, timeout: timeoutMs, maximumAge: 0 },
    )
  })
}
