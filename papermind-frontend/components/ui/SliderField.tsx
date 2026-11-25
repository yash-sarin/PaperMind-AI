"use client";

import * as Slider from "@radix-ui/react-slider";
import InfoTooltip from "./InfoTooltip";

interface SliderFieldProps {
    label: string;
    description: string;
    value: number;
    onChange: (value: number) => void;
    min: number;
    max: number;
    step?: number;
    recommended?: string;
    leftLabel?: string;
    rightLabel?: string;
}

export default function SliderField({
    label,
    description,
    value,
    onChange,
    min,
    max,
    step = 0.1,
    recommended,
    leftLabel,
    rightLabel,
}: SliderFieldProps) {
    return (
        <div className="space-y-3">

            <div className="flex items-center justify-between">

                <div className="flex items-center gap-2">

                    <label className="text-sm font-medium">
                        {label}
                    </label>

                    <InfoTooltip
                        title={label}
                        description={description}
                    />

                </div>

                <span
                    className="
                        rounded-lg
                        bg-indigo-100
                        px-2.5
                        py-1
                        text-sm
                        font-semibold
                        text-indigo-700
                    "
                >
                    {value}
                </span>

            </div>

            {(leftLabel || rightLabel) && (

                <div className="flex justify-between text-xs text-muted-foreground">

                    <span>{leftLabel}</span>

                    <span>{rightLabel}</span>

                </div>

            )}

            <Slider.Root
                value={[value]}
                min={min}
                max={max}
                step={step}
                onValueChange={(v) => onChange(v[0])}
                className="
                    relative
                    flex
                    h-5
                    w-full
                    touch-none
                    select-none
                    items-center
                "
            >

                <Slider.Track
                    className="
                        relative
                        h-2
                        grow
                        overflow-hidden
                        rounded-full
                        bg-muted
                    "
                >

                    <Slider.Range
                        className="
                            absolute
                            h-full
                            bg-indigo-600
                        "
                    />

                </Slider.Track>

                <Slider.Thumb
                    className="
                        block
                        h-5
                        w-5
                        rounded-full
                        border-2
                        border-indigo-600
                        bg-card
                        shadow
                        transition
                        hover:scale-110
                        focus:outline-none
                    "
                />

            </Slider.Root>

            {recommended && (

                <div
                    className="
                        rounded-xl
                        border
                        border-emerald-200
                        bg-emerald-50
                        p-3
                    "
                >

                    <p className="text-sm text-emerald-700">
                        <span className="font-semibold">
                            Recommended:
                        </span>{" "}
                        {recommended}
                    </p>

                </div>

            )}

        </div>
    );
}