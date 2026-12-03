import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import { Button } from "@tortu-ai/sane-ui/ui/button";

/**
 * Button primitive stories for sane-core's shadcn/@base-ui Button (six variants × eight sizes). Previews
 * under every mode (light/dark) and brand theme via the global toolbar
 * decorator in .storybook/preview.tsx.
 */
const meta: Meta<typeof Button> = {
  title: "Primitives/Button",
  component: Button,
  argTypes: {
    variant: {
      control: "select",
      options: ["default", "secondary", "outline", "ghost", "destructive", "link"],
    },
    size: {
      control: "select",
      options: ["default", "xs", "sm", "lg", "icon", "icon-xs", "icon-sm", "icon-lg"],
    },
  },
};
export default meta;

type Story = StoryObj<typeof Button>;

export const Default: Story = { args: { variant: "default", children: "Continue" } };
export const Secondary: Story = { args: { variant: "secondary", children: "Cancel" } };
export const Outline: Story = { args: { variant: "outline", children: "Edit" } };
export const Ghost: Story = { args: { variant: "ghost", children: "Dismiss" } };
export const Destructive: Story = { args: { variant: "destructive", children: "Delete" } };
export const Link: Story = { args: { variant: "link", children: "Learn more" } };

export const Disabled: Story = {
  args: { variant: "default", children: "Saving…", disabled: true },
};

export const AllVariantsAndSizes: Story = {
  render: () => (
    <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
      {(["default", "secondary", "outline", "ghost", "destructive", "link"] as const).map(
        (variant) => (
          <div key={variant} style={{ display: "flex", gap: "0.75rem", alignItems: "center" }}>
            {(["sm", "default", "lg"] as const).map((size) => (
              <Button key={size} variant={variant} size={size}>
                {variant} {size}
              </Button>
            ))}
          </div>
        ),
      )}
    </div>
  ),
};
