"use client";

type CatalogSourceSelectProps = {
  className: string;
  selected: string;
  options: readonly { value: string; label: string }[];
};

export default function CatalogSourceSelect({ className, selected, options }: CatalogSourceSelectProps) {
  return (
    <select
      className={className}
      defaultValue={selected}
      id="book-search-source"
      name="source"
      onChange={(event) => event.currentTarget.form?.requestSubmit()}
    >
      {options.map((option) => (
        <option key={option.value} value={option.value}>
          {option.label}
        </option>
      ))}
    </select>
  );
}
