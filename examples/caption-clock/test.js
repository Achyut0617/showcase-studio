const assert = require("node:assert/strict");
const { toSrt } = require("./clock");
assert.equal(toSrt(0), "00:00:00,000");
assert.equal(toSrt(62500), "00:01:02,500");
assert.equal(toSrt(3600001), "01:00:00,001");
assert.throws(() => toSrt(-1), RangeError);
assert.throws(() => toSrt(2.5), RangeError);
console.log("5 checks passed");
