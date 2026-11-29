import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import GenrePicker from "./GenrePicker";

const groups = [
  { family: "Rock", genres: ["Alternative Rock", "Classic Rock"] },
];

describe("GenrePicker", () => {
  it("filters and selects a genre", () => {
    const onChange = vi.fn();
    render(
      <GenrePicker groups={groups} selected={[]} onChange={onChange} max={5} />,
    );

    fireEvent.change(screen.getByPlaceholderText("Search genres..."), {
      target: { value: "alternative" },
    });
    expect(screen.queryByText("Classic Rock")).not.toBeInTheDocument();
    fireEvent.click(screen.getByText("Alternative Rock"));

    expect(onChange).toHaveBeenCalledWith(["Alternative Rock"]);
  });

  it("disables new selections at the maximum", () => {
    render(
      <GenrePicker
        groups={groups}
        selected={["Alternative Rock"]}
        onChange={() => {}}
        max={1}
      />,
    );
    expect(screen.getByText("Classic Rock")).toBeDisabled();
    expect(screen.getByText("Alternative Rock")).not.toBeDisabled();
  });
});
