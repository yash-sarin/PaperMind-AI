const test = require("node:test");
const assert = require("node:assert/strict");
const { resolveResponseCitations, responseExportText } = require("../utils/responseEvidence.ts");

const answer = "# Answer\n\nLSTF stands for Long Sequence Time-Series Forecasting.\n\n# Evidence\n\n- Claim: LSTF stands for Long Sequence Time-Series Forecasting\n  - Document: Informer\n  - Section: Abstract\n  - Page: Not specified";
const definition = { filename: "comp.pdf", page: 1, preview: "The problem of long sequence time-series forecasting (LSTF)." };
const benchmark = { filename: "comp.pdf", page: 6, preview: "Under the LSTF settings, we prolong the prediction window." };

test("a unique acronym definition resolves an omitted page among retrieved pages", () => {
    const resolved = resolveResponseCitations(answer, [benchmark, definition]);
    assert.equal(resolved, answer.replace("Page: Not specified", "Page: 1"));
    const provided = answer.replace("Page: Not specified", "Page: 6");
    assert.equal(resolveResponseCitations(provided, [benchmark, definition]), provided);
});

test("an absent, ambiguous or cross-document match does not invent a citation", () => {
    assert.equal(resolveResponseCitations(answer, [benchmark, { ...definition, preview: "LSTF demands high prediction capacity." }]), answer);
    assert.equal(resolveResponseCitations(answer, [definition, { ...definition, page: 7 }]), answer);
    assert.equal(resolveResponseCitations(answer, [benchmark, { ...definition, filename: "other.pdf" }]), answer);
});

test("response downloads retain the full answer and distinct source references", () => {
    const evidence = { ...definition, section: "Abstract" };
    const exportText = responseExportText(answer, [evidence, { ...evidence }, benchmark]);
    assert.ok(exportText.startsWith(answer + "\n\n# Sources\n\n"));
    assert.equal(exportText.split("\ncomp.pdf\n").length - 1, 2);
    assert.match(exportText, /comp\.pdf\nPage 1\nSection: Abstract\nThe problem of long sequence/);
    assert.match(exportText, /comp\.pdf\nPage 6\nUnder the LSTF settings/);
    assert.equal(responseExportText(answer, []), answer);
});
