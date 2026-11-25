const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const { createElement } = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
const ts = require("typescript");
const responseEvidence = require("../utils/responseEvidence.ts");

function loadComponent(name, imports, result = "default") {
    const file = path.join(__dirname, "../components/chat", name + ".tsx");
    const { outputText } = ts.transpileModule(fs.readFileSync(file, "utf8"), {
        compilerOptions: {
            jsx: ts.JsxEmit.ReactJSX,
            module: ts.ModuleKind.CommonJS,
            esModuleInterop: true,
        },
        fileName: file,
    });
    const exports = {};
    new Function("require", "exports", outputText)(
        (id) => Object.hasOwn(imports, id) ? imports[id] : require(id),
        exports,
    );
    return result === "module" ? exports : exports.default;
}

const QuizCard = loadComponent("QuizCard", {
    "@/components/markdown/MarkdownRenderer": ({ content }) => createElement("p", null, content),
});
const ChatMessage = loadComponent("ChatMessage", {
    "./QuizCard": QuizCard,
    "./ChatAnswer": () => null,
    "./Sources": () => null,
    "./Flashcard": () => null,
    "@/utils/pdf": {},
    "@/utils/responseEvidence": responseEvidence,
});
const props = {
    question: "Generate a quiz.",
    answer: "",
    sources: [],
    resolvePaper: () => undefined,
    onSelectPaper: () => {},
};

test("the pending message shows the loading state", () => {
    const html = renderToStaticMarkup(createElement(ChatMessage, props));
    assert.match(html, /Thinking/);
    assert.doesNotMatch(html, /No quiz questions were generated/);
});

test("a completed empty quiz shows the empty state and clears loading", () => {
    const html = renderToStaticMarkup(createElement(ChatMessage, { ...props, quizQuestions: [] }));
    assert.match(html, /No quiz questions were generated/);
    assert.doesNotMatch(html, /Thinking/);
});

test("a completed nonempty quiz renders its question and answer controls", () => {
    const quizQuestions = [{
        question: "Which option fills the blank?",
        options: ["A", "B", "C", "D"],
        answer: 1,
        correct_answer: "B",
        explanation: "The indexed paper supports B.",
    }];
    const html = renderToStaticMarkup(createElement(ChatMessage, { ...props, quizQuestions }));
    assert.match(html, /Which option fills the blank/);
    assert.match(html, /Answer 2: B/);
    assert.doesNotMatch(html, /Thinking|No quiz questions were generated/);
});

function findElement(tree, predicate) {
    if (Array.isArray(tree)) {
        for (const subtree of tree) {
            const match = findElement(subtree, predicate);
            if (match) return match;
        }
    } else if (tree && typeof tree === "object") {
        if (predicate(tree)) return tree;
        return findElement(tree.props?.children, predicate);
    }
}

test("source controls send the cited document and page to the PDF workspace", () => {
    const requests = [];
    const errors = [];
    const Sources = loadComponent("Sources", {
        react: { useMemo: callback => callback() },
        "react-hot-toast": { toast: { error: message => errors.push(message) } },
    });
    const filename = "Paper name.pdf";
    const tree = Sources({
        sources: [{ filename, page: 2, chunk_number: 0, score: 1 }],
        onOpenSource: (...args) => { requests.push(args); return true; },
    });
    const button = findElement(tree, node => node.type === "button" &&
        JSON.stringify(node.props.children).includes("Open PDF"));
    button.props.onClick();
    assert.deepEqual(errors, []);
    assert.deepEqual(requests, [[filename, 2]]);
});

test("Flashcard sources follow the current card across reveal, navigation and restart", () => {
    const state = [];
    let hook = 0;
    const opened = [];
    const Flashcard = loadComponent("Flashcard", {
        react: {
            useState(initial) {
                const id = hook++;
                if (!(id in state)) state[id] = typeof initial === "function" ? initial() : initial;
                return [state[id], next => { state[id] = typeof next === "function" ? next(state[id]) : next; }];
            },
        },
        "@/components/markdown/MarkdownRenderer": ({ content }) => createElement("span", null, content),
    });
    const cards = [
        { question: "First question", answer: "First answer",
          sources: [{ filename: "first.pdf", page: 1, chunk_number: 0, excerpt: "First excerpt" }] },
        { question: "Second question", answer: "Second answer",
          sources: [{ filename: "second.pdf", page: 6, chunk_number: 4, excerpt: "Second excerpt" }] },
        { question: "Old question", answer: "Old answer" },
    ];
    const deck = () => {
        hook = 0;
        return Flashcard({ cards, resolvePaper: filename => filename === "first.pdf" ? filename : undefined,
            onOpenSource: (...args) => { opened.push(args); return true; } });
    };
    const press = (tree, match) => findElement(tree, node => node.type === "button" && match(node.props)).props.onClick();
    const render = () => renderToStaticMarkup(deck());

    assert.match(render(), /first\.pdf, page 1/);
    press(deck(), props => props.children?.join?.("") === "first.pdf, page 1");
    assert.deepEqual(opened, [["first.pdf", 1]]);
    press(deck(), props => "aria-pressed" in props);
    assert.match(render(), /First answer/);
    assert.match(render(), /first\.pdf, page 1/);
    press(deck(), props => props["aria-label"] === "Next card");
    assert.match(render(), /Second question/);
    assert.match(render(), /second\.pdf, page 6/);
    assert.doesNotMatch(render(), /first\.pdf|Second answer/);
    assert.equal(findElement(deck(), node => node.type === "button" && node.props.children?.join?.("") === "second.pdf, page 6"), undefined);
    press(deck(), props => props["aria-label"] === "Next card");
    assert.match(render(), /Source citation unavailable/);
    assert.doesNotMatch(render(), /second\.pdf|page 6/);
    press(deck(), props => props["aria-label"] === "Restart flashcards");
    assert.match(render(), /First question/);
    assert.match(render(), /first\.pdf, page 1/);
});

test("the launcher opens and activates only the verified composer tools", () => {
    const menu = loadComponent("AIModeMenu", {}, "module");
    const Composer = loadComponent("ChatComposer", {
        "./AIModeMenu": menu,
        "./ActiveModeChip": () => null,
        "./AutoResizeTextarea": () => null,
        "./SendButton": () => null,
    });
    const expected = [
        ["Study Guide", "notebook"], ["Flashcards", "flashcards"], ["Quiz", "quiz"],
    ];
    let closed = 0;
    const chosen = [];
    const renderMenu = open => menu.default({
        open, mode: "chat", onClose: () => closed++, onModeChange: mode => chosen.push(mode),
    });
    assert.equal(renderMenu(false), null);
    const tree = renderMenu(true);
    for (const [label] of expected) {
        const button = findElement(tree, node => node.type === "button" &&
            JSON.stringify(node.props.children).includes(JSON.stringify(label)));
        assert.ok(button);
        button.props.onClick();
    }
    assert.deepEqual(chosen, expected.map(([, mode]) => mode));
    assert.equal(closed, expected.length);
    assert.doesNotMatch(renderToStaticMarkup(tree), /Upload PDF|Coming soon|>Chat<|Research Summary|Compare Papers|Multi-PDF Chat|Review Paper/);
    assert.equal(menu.isAvailableMode("chat"), true);
    assert.ok(expected.every(([, mode]) => menu.isAvailableMode(mode)));
    assert.ok(["summary", "compare", "multi", "review", "unknown", undefined].every(mode => !menu.isAvailableMode(mode)));
    assert.match(renderToStaticMarkup(createElement(Composer, {question: "", mode: "quiz"})), /aria-expanded="false"/);
});

test("citation switches paper and page together and Library selection resets the page", () => {
    let slot = 0;
    const papers = ["a.pdf", "b.pdf"].map(filename => ({ filename, filepath: "uploads/" + filename, file_url: "/" + filename }));
    const state = [papers, 0, "chat"];
    const Library = () => null;
    const Chat = () => null;
    const Viewer = () => null;
    const Home = loadComponent("../../app/page", {
        react: {
            useState(initial) {
                const index = slot++;
                if (!(index in state)) state[index] = initial;
                return [state[index], value => { state[index] = value; }];
            },
            useEffect() {},
            useRef() { return { current: null }; },
        },
        "next/dynamic": () => Viewer,
        "@/components/layout/Header": () => null,
        "@/components/papers/PaperSidebar": Library,
        "@/components/chat/ChatCard": Chat,
        "@/utils/workspace": {},
    });
    const view = component => { slot = 0; return findElement(Home(), node => node.type === component).props; };
    assert.equal(view(Viewer).page, 1);
    view(Chat).onSelectPaper("uploads/b.pdf", 6);
    assert.equal(view(Viewer).filename, "b.pdf");
    assert.equal(view(Viewer).page, 6);
    assert.equal(state[3], "PDF");
    view(Library).onSelect(0);
    assert.equal(view(Viewer).filename, "a.pdf");
    assert.equal(view(Viewer).page, 1);
});

test("submitting Quiz with no paper shows upload guidance in an empty chat", async () => {
    let slot = 0;
    const state = [];
    const ChatInput = () => null;
    const Card = loadComponent("ChatCard", {
        react: {
            useState(initial) {
                const index = slot++;
                if (!(index in state)) state[index] = initial;
                return [state[index], value => { state[index] = value; }];
            },
            useEffect() {},
            useRef() { return { current: null }; },
        },
        "./ChatInput": ChatInput,
        "./ChatMessage": () => null,
        "./AIModeMenu": loadComponent("AIModeMenu", {}, "module"),
        "@/components/ui/Card": ({children}) => createElement("section", null, children),
        "@/services/chat": {},
        "@/utils/workspace": { WorkspaceStorage: { getPaperKey: () => "__no_document__" } },
    });
    const props = {document: null, papers: [], mode: "quiz"};
    const before = Card(props);
    assert.doesNotMatch(renderToStaticMarkup(before), /Please upload a paper first/);
    await findElement(before, node => node.type === ChatInput).props.onSubmit();
    slot = 0;
    const after = Card(props);
    assert.match(renderToStaticMarkup(after), /role="alert"[^>]*>Please upload a paper first\./);
    assert.equal(findElement(after, node => node.type === ChatInput).props.loading, false);
});

test("Library waits for backend deletion and preserves the row on failure or cancel", async () => {
    const deleted = [];
    const errors = [];
    let complete;
    let confirm = true;
    let requests = 0;
    const Sidebar = loadComponent("../papers/PaperSidebar", {
        react: { useState: initial => [initial, () => {}] },
        "react-hot-toast": { toast: { success() {}, error: message => errors.push(message) } },
        "@/components/upload/UploadStatus": () => null,
        "@/services/upload": {
            deleteDocument(filename) {
                requests++;
                assert.equal(filename, "Temporary audit.pdf");
                return new Promise((resolve, reject) => { complete = {resolve, reject}; });
            },
        },
    });
    const existingWindow = globalThis.window;
    globalThis.window = { confirm: () => confirm };
    try {
        const view = Sidebar({
            papers: [{filename: "Temporary audit.pdf", filepath: "uploads/Temporary audit.pdf", pages: 1}],
            activePaper: 0, fileInputRef: {current: null}, onDelete: filepath => deleted.push(filepath),
        });
        const remove = findElement(view, node => node.props?.["aria-label"] === "Delete Temporary audit.pdf");
        const click = () => remove.props.onClick({ stopPropagation() {} });
        click();
        assert.deepEqual(deleted, []);
        complete.reject(new Error("Index unavailable"));
        await new Promise(setImmediate);
        assert.deepEqual(deleted, []);
        assert.deepEqual(errors, ["Index unavailable"]);
        confirm = false;
        click();
        assert.equal(requests, 1);
        confirm = true;
        click();
        complete.resolve();
        await new Promise(setImmediate);
        assert.deepEqual(deleted, ["uploads/Temporary audit.pdf"]);
    } finally {
        if (existingWindow === undefined) delete globalThis.window;
        else globalThis.window = existingWindow;
    }
});
