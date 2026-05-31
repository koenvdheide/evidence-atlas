type BadgeProps = {
  children: string | number | null | undefined;
  tone?: "source" | "study" | "support" | "status" | "safety" | "neutral";
  rawValue?: string | number | null;
};

export default function Badge({ children, tone = "neutral", rawValue }: BadgeProps) {
  if (children === null || children === undefined || children === "") {
    return null;
  }

  const dataValue =
    rawValue === null || rawValue === undefined || rawValue === "" ? undefined : String(rawValue);

  return (
    <span className={`badge badge-${tone}`} data-value={dataValue}>
      {children}
    </span>
  );
}
