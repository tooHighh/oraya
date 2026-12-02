'use strict';

const path = require('node:path');

const pythonExecutable = process.env.ORAYA_PYTHON || path.resolve(__dirname, '../.venv/Scripts/python.exe');

module.exports = { pythonExecutable };
