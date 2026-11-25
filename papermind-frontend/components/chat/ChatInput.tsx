"use client";

import ChatComposer from "./ChatComposer";

import {
    AIMode,
} from "./AIModeMenu";

interface Props {

    question: string;

    setQuestion: (
        value: string
    ) => void;

    onSubmit: () => void;

    loading: boolean;

    mode: AIMode;

    setMode: (
        mode: AIMode
    ) => void;

    allowEmptySubmit: boolean;

}

export default function ChatInput({

    question,

    setQuestion,

    onSubmit,

    loading,


    mode,

    setMode,

    allowEmptySubmit,

}: Props) {

    return (

        <ChatComposer

            question={question}

            setQuestion={setQuestion}

            onSubmit={onSubmit}

            loading={loading}

            mode={mode}

            setMode={setMode}

            allowEmptySubmit={allowEmptySubmit}

        />

    );

}
