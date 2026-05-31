export default function BoundaryNotice() {
  return (
    <section className="boundary-band" aria-label="Safety boundary">
      <div className="content-wrap boundary-notice">
        <strong>Safety boundary.</strong>{" "}
        This atlas does not provide medical advice, dosing guidance, synthesis instructions,
        procurement advice, compound optimization guidance, self-experimentation guidance, or
        therapeutic recommendations. Evidence labels are triage aids for source review.
      </div>
    </section>
  );
}
