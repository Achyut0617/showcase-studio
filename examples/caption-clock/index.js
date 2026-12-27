const { toSrt } = require("./clock");
const milliseconds = Number(process.argv[2]);
console.log(toSrt(milliseconds));
