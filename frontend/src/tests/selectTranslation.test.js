import "@testing-library/jest-dom";
import { fireEvent, render, screen } from "@testing-library/react";
import { Select } from "antd";

test("a translator can wrap visible choices without breaking the Select search mirror", () => {
  const onChange = jest.fn();
  const { container } = render(
    <Select
      mode="tags"
      open
      onChange={onChange}
      options={[{ label: "Mentoring", value: "mentoring" }]}
    />
  );
  const input = screen.getByRole("combobox");
  fireEvent.change(input, { target: { value: "Ment" } });

  const mirror = container.querySelector(".ant-select-selection-search-mirror");
  expect(mirror).toHaveTextContent("Ment");
  const option = screen.getByText("Mentoring", {
    selector: ".ant-select-item-option-content",
  });

  // Model the translation engine wrapping text in a browser-owned element.
  // Only the hidden measurement text should opt out of translation.
  for (const target of [option, mirror]) {
    if (target.closest('[translate="no"]')) continue;
    const translated = document.createElement("font");
    translated.append(
      target === option ? "Translated choice" : "Translated search"
    );
    target.replaceChild(translated, target.firstChild);
  }

  fireEvent.change(input, { target: { value: "" } });

  expect(input).toHaveValue("");
  expect(option).toHaveTextContent("Translated choice");
  expect(mirror).toHaveAttribute("translate", "no");
  expect(mirror).not.toHaveTextContent(/Ment|Translated search/);

  fireEvent.click(option);
  expect(onChange).toHaveBeenCalledWith(
    ["mentoring"],
    [{ label: "Mentoring", value: "mentoring" }]
  );
});
