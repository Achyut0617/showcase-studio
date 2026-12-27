# Caption Clock

Caption Clock is a small Node.js command line tool for subtitle editors.
It converts a whole number of milliseconds to an SRT timestamp.
It runs offline with no third-party dependencies.

Run `npm start` to convert 62500 milliseconds to 00:01:02,500.
Try `node index.js 9876` for another timestamp. Run `npm test` for checks.

The entry point index.js reads the first argument and prints the result.
The function toSrt in clock.js rejects negative or fractional values,
then splits the input into hours, minutes, seconds and milliseconds.
test.js checks the formatting and ensures invalid inputs are rejected.
