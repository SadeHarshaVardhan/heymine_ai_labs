/**
 * controllers/executionController.js
 *
 * runCode  — run code with optional stdin, return stdout/stderr
 * submitCode — judge code against provided test cases, return pass/fail results
 */

const localExecutionService = require('../services/localExecutionService');
const judgeService = require('../services/judgeService');

const SUPPORTED = ['python', 'java', 'c', 'cpp'];

// ── Run Code ─────────────────────────────────────────────────────────────────
exports.runCode = async (req, res) => {
  try {
    const { language, code, stdin = '' } = req.body;

    if (!language || !code) {
      return res.status(400).json({ success: false, error: 'Missing required fields: language, code' });
    }
    if (!SUPPORTED.includes(language)) {
      return res.status(400).json({ success: false, error: `Unsupported language: ${language}` });
    }

    const result = await localExecutionService.execute({ language, code, stdin, timeout: 5000 });
    return res.json({
      success:  true,
      stdout:   result.stdout,
      stderr:   result.stderr,
      output:   result.stdout || result.stderr || '',
      exitCode: result.exitCode,
      timedOut: result.timedOut || false,
    });
  } catch (error) {
    console.error('Run error:', error);
    return res.status(500).json({ success: false, error: error.message || 'Execution failed' });
  }
};

// ── Submit Code ───────────────────────────────────────────────────────────────
exports.submitCode = async (req, res) => {
  try {
    const { language, code, questionId } = req.body;

    if (!language || !code) {
      return res.status(400).json({ success: false, error: 'Missing required fields: language, code' });
    }
    if (!SUPPORTED.includes(language)) {
      return res.status(400).json({ success: false, error: `Unsupported language: ${language}` });
    }

    const judgeResult = await judgeService.judge({ questionId, language, code });

    return res.json({
      success: true,
      results: judgeResult.visibleResults.map((r, i) => ({
        input:    r.input || '',
        expected: r.expected || '',
        actual:   r.actual || '',
        passed:   r.passed,
        stdout:   r.actual || '',
        stderr:   r.stderr || '',
        exitCode: r.exitCode || 0,
      })),
      summary: {
        total:  judgeResult.totalTests,
        passed: judgeResult.totalPassed,
        failed: judgeResult.totalFailed,
      },
      verdict:       judgeResult.verdict,
      isAccepted:    judgeResult.isAccepted,
      hiddenPassed:  judgeResult.hiddenPassed,
      visiblePassed: judgeResult.visiblePassed,
      hiddenSummary: judgeResult.hiddenSummary,
      executionTime: judgeResult.executionTime,
    });

  } catch (error) {
    console.error('Submit error:', error);
    return res.status(500).json({ success: false, error: error.message || 'Submission failed' });
  }
};
