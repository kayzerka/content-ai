// Civil-time conversion only. No astronomical calculations.
const pad = n => String(n).padStart(2, '0');
function utcStamp(year, month, day, hour, minute, second) {
  const value = new Date(0);
  value.setUTCFullYear(year, month - 1, day);
  value.setUTCHours(hour, minute, second, 0);
  return value.getTime();
}
function offsetText(seconds) {
  const sign = seconds < 0 ? '-' : '+';
  const value = Math.abs(seconds);
  const suffix = value % 60 ? `:${pad(value % 60)}` : '';
  return `${sign}${pad(Math.floor(value / 3600))}:${pad(Math.floor(value / 60) % 60)}${suffix}`;
}
export function resolveLocalTime(date, time, zone) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || !/^\d{2}:\d{2}(:\d{2})?$/.test(time)) {
    throw new Error('Введіть коректні дату та час питання.');
  }
  const [year, month, day] = date.split('-').map(Number);
  const [hour, minute, second = 0] = time.split(':').map(Number);
  const civil = utcStamp(year, month, day, hour, minute, second);
  const check = new Date(civil);
  if (year < 1 || check.getUTCFullYear() !== year || check.getUTCMonth() + 1 !== month ||
      check.getUTCDate() !== day || hour > 23 || minute > 59 || second > 59) {
    throw new Error('Введіть коректні дату та час питання.');
  }
  let formatter;
  try {
    formatter = new Intl.DateTimeFormat('en-GB', {timeZone: zone, calendar: 'gregory',
      numberingSystem: 'latn', year: 'numeric', month: '2-digit', day: '2-digit',
      hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23'});
  } catch { throw new Error('Введіть коректний часовий пояс IANA.'); }
  const localStamp = instant => {
    const parts = Object.fromEntries(formatter.formatToParts(new Date(instant))
      .filter(part => part.type !== 'literal').map(part => [part.type, Number(part.value)]));
    return utcStamp(parts.year, parts.month, parts.day, parts.hour, parts.minute, parts.second);
  };
  // Gather offsets on both sides of nearby transitions, then require an exact
  // round trip. Includes half-hour transitions, skipped days, and second offsets.
  const offsets = new Set();
  for (let minutes = -48 * 60; minutes <= 48 * 60; minutes += 30) {
    const instant = civil + minutes * 60000;
    offsets.add((localStamp(instant) - instant) / 1000);
  }
  return [...offsets].map(offset => ({offset, instant: civil - offset * 1000}))
    .filter(({instant}) => localStamp(instant) === civil)
    .sort((a, b) => a.instant - b.instant)
    .map(({offset, instant}) => ({
      datetime: `${date}T${pad(hour)}:${pad(minute)}:${pad(second)}${offsetText(offset)}`,
      offset: offsetText(offset), utc: new Date(instant).toISOString(),
    }));
}
