"use client";

import * as Switch from "@radix-ui/react-switch";
import InfoTooltip from "./InfoTooltip";

interface SwitchFieldProps {
    label: string;
    description: string;
    checked: boolean;
    onChange: (checked: boolean) => void;
}

export default function SwitchField({
    label,
    description,
    checked,
    onChange,
}: SwitchFieldProps) {
    return (
        <div className="flex items-center justify-between rounded-xl border border-border p-4">

            <div>

                <div className="flex items-center gap-2">

                    <label className="text-sm font-medium">
                        {label}
                    </label>

                    <InfoTooltip
                        title={label}
                        description={description}
                    />

                </div>

            </div>

            <Switch.Root
                checked={checked}
                onCheckedChange={onChange}
                className="
                    relative
                    h-6
                    w-11
                    rounded-full
                    bg-muted-foreground/40
                    transition
                    data-[state=checked]:bg-indigo-600
                "
            >

                <Switch.Thumb
                    className="
                        block
                        h-5
                        w-5
                        translate-x-0.5
                        rounded-full
                        bg-card
                        shadow
                        transition-transform
                        data-[state=checked]:translate-x-5
                    "
                />

            </Switch.Root>

        </div>
    );
}