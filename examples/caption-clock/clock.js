function toSrt(ms) {
  if (!Number.isSafeInteger(ms) || ms < 0) {
    throw new RangeError("Expected non-negative whole milliseconds");
  }
  const pad = (n, width = 2) => String(n).padStart(width, "0");
  const hours = Math.floor(ms / 3600000);
  const minutes = Math.floor(ms / 60000) % 60;
  const seconds = Math.floor(ms / 1000) % 60;
  return [hours, minutes, seconds].map(n => pad(n)).join(":") + "," + pad(ms % 1000, 3);
}
module.exports = { toSrt };
