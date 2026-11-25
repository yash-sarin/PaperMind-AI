"use client";

import * as Select from "@radix-ui/react-select";
import {
    ChevronDown,
    Check,
} from "lucide-react";
import InfoTooltip from "./InfoTooltip";

interface Option {
    label: string;
    value: string;
}

interface SelectFieldProps {
    label: string;
    description: string;
    value: string;
    onChange: (value: string) => void;
    options: Option[];
}

export default function SelectField({
    label,
    description,
    value,
    onChange,
    options,
}: SelectFieldProps) {
    return (
        <div className="space-y-2">

            <div className="flex items-center gap-2">

                <label className="text-sm font-medium">
                    {label}
                </label>

                <InfoTooltip
                    title={label}
                    description={description}
                />

            </div>

            <Select.Root
                value={value}
                onValueChange={onChange}
            >

                <Select.Trigger
                    className="
                        flex
                        h-11
                        w-full
                        items-center
                        justify-between
                        rounded-xl
                        border
                        border-input
                        bg-card
                        px-4
                        text-sm
                        shadow-sm
                        outline-none
                        transition
                        hover:border-indigo-400
                        focus:border-indigo-500
                    "
                >

                    <Select.Value />

                    <Select.Icon>
                        <ChevronDown
                            size={18}
                            className="text-muted-foreground"
                        />
                    </Select.Icon>

                </Select.Trigger>

                <Select.Portal>

                    <Select.Content
                        position="popper"
                        className="
                            z-50
                            w-[var(--radix-select-trigger-width)]
                            overflow-hidden
                            rounded-xl
                            border
                            border-border
                            bg-popover
                            shadow-xl
                        "
                    >

                        <Select.Viewport className="p-1">

                            {options.map((option) => (

                                <Select.Item
                                    key={option.value}
                                    value={option.value}
                                    className="
                                        relative
                                        flex
                                        cursor-pointer
                                        select-none
                                        items-center
                                        rounded-lg
                                        py-2.5
                                        pl-9
                                        pr-3
                                        text-sm
                                        outline-none
                                        transition
                                        hover:bg-indigo-50
                                        data-[highlighted]:bg-indigo-50
                                    "
                                >

                                    <Select.ItemIndicator
                                        className="
                                            absolute
                                            left-3
                                        "
                                    >
                                        <Check
                                            size={16}
                                            className="text-indigo-600"
                                        />
                                    </Select.ItemIndicator>

                                    <Select.ItemText>
                                        {option.label}
                                    </Select.ItemText>

                                </Select.Item>

                            ))}

                        </Select.Viewport>

                    </Select.Content>

                </Select.Portal>

            </Select.Root>

        </div>
    );
}