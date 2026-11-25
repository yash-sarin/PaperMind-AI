import jsPDF from "jspdf";
import { QuizQuestion, Flashcard } from "@/types/chat";

function addTitle(doc: jsPDF, title: string) {
    doc.setFontSize(18);
    doc.text(title, 20, 20);
}

export function exportTextToPDF(
    title: string,
    content: string,
    filename: string
) {
    const doc = new jsPDF();

    addTitle(doc, title);

    doc.setFontSize(11);
    // The built-in PDF typeface cannot encode PDF-extraction ligatures.
    const readableContent = content.replace(/[\uFB00-\uFB06]/g, char => char.normalize("NFKC"));
    const lines = doc.splitTextToSize(readableContent, 170);

    let y = 35;

    lines.forEach((line: string) => {
        if (y > 280) {
            doc.addPage();
            y = 20;
        }

        doc.text(line, 20, y);
        y += 7;
    });

    doc.save(filename);
}

export function exportQuizToPDF(
    questions: QuizQuestion[]
) {
    const doc = new jsPDF();

    addTitle(doc, "PaperMind AI - Quiz");

    let y = 35;

    questions.forEach((q, index) => {
        if (y > 250) {
            doc.addPage();
            y = 20;
        }

        doc.setFontSize(13);
        doc.text(`${index + 1}. ${q.question}`, 20, y);

        y += 8;

        q.options.forEach((option, i) => {
            doc.setFontSize(11);

            const prefix =
                i === q.answer ? "✓ " : "• ";

            doc.text(prefix + option, 25, y);

            y += 6;
        });

        doc.setFontSize(10);
        doc.text(`Explanation: ${q.explanation}`, 25, y);

        y += 12;
    });

    doc.save("PaperMind-Quiz.pdf");
}

export function exportFlashcardsToPDF(
    flashcards: Flashcard[]
) {
    const doc = new jsPDF();

    addTitle(doc, "PaperMind AI - Flashcards");

    let y = 35;

    flashcards.forEach((card, index) => {
        if (y > 250) {
            doc.addPage();
            y = 20;
        }

        doc.setFontSize(13);
        doc.text(`${index + 1}. ${card.question}`, 20, y);

        y += 8;

        doc.setFontSize(11);
        doc.text(`Answer: ${card.answer}`, 25, y);

        y += 14;
    });

    doc.save("PaperMind-Flashcards.pdf");
}

export function exportFlashcardsToCSV(
    flashcards: Flashcard[]
) {
    const rows = [
        ["Question", "Answer"],
        ...flashcards.map(card => [
            card.question,
            card.answer,
        ]),
    ];

    const csv = rows
        .map(row =>
            row
                .map(value =>
                    `"${String(value).replace(/"/g, '""')}"`
                )
                .join(",")
        )
        .join("\n");

    const blob = new Blob([csv], {
        type: "text/csv;charset=utf-8;",
    });

    const url = URL.createObjectURL(blob);

    const link = document.createElement("a");

    link.href = url;
    link.download = "PaperMind-Flashcards.csv";

    document.body.appendChild(link);

    link.click();

    document.body.removeChild(link);

    URL.revokeObjectURL(url);
}

export function exportQuizToCSV(
    questions: QuizQuestion[]
) {
    const rows = [
        ["Question", "Option A", "Option B", "Option C", "Option D", "Correct Answer", "Explanation"],
        ...questions.map(q => [
            q.question,
            q.options[0] ?? "",
            q.options[1] ?? "",
            q.options[2] ?? "",
            q.options[3] ?? "",
            typeof q.answer === "number"
                ? q.options[q.answer]
                : q.answer,
            q.explanation,
        ]),
    ];

    const csv = rows
        .map(row =>
            row
                .map(value =>
                    `"${String(value).replace(/"/g, '""')}"`
                )
                .join(",")
        )
        .join("\n");

    const blob = new Blob([csv], {
        type: "text/csv;charset=utf-8;",
    });

    const url = URL.createObjectURL(blob);

    const link = document.createElement("a");

    link.href = url;
    link.download = "PaperMind-Quiz.csv";

    document.body.appendChild(link);

    link.click();

    document.body.removeChild(link);

    URL.revokeObjectURL(url);
}

export function exportTextToTXT(
    content: string,
    filename: string
) {
    const blob = new Blob(
        [content],
        {
            type: "text/plain;charset=utf-8",
        }
    );

    const url = URL.createObjectURL(blob);

    const link = document.createElement("a");

    link.href = url;
    link.download = filename;

    document.body.appendChild(link);

    link.click();

    document.body.removeChild(link);

    URL.revokeObjectURL(url);
}
