"use client";

import { Loader2, SendHorizontal } from "lucide-react";

interface Props {

    loading: boolean;

    disabled: boolean;

    onClick: () => void;

}

export default function SendButton({

    loading,

    disabled,

    onClick,

}: Props) {

    return (

        <button
            onClick={onClick}
            disabled={loading || disabled}
            className="
                flex
                h-9
                w-9
                shrink-0
                items-center
                justify-center
                rounded-lg
                bg-primary
                text-primary-foreground
                transition-colors
                hover:bg-primary/90
                disabled:cursor-not-allowed
                disabled:opacity-50
            "
        >

            {loading ? (

                <Loader2
                    className="
                        h-4
                        w-4
                        animate-spin
                    "
                />

            ) : (

                <SendHorizontal
                    className="h-4 w-4"
                />

            )}

        </button>

    );

}