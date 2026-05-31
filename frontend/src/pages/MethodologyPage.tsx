import MarkdownPage from "../components/MarkdownPage";
import { methodologyMd, safetyMd } from "../markdown";

export default function MethodologyPage() {
  return <MarkdownPage markdown={`${methodologyMd}\n\n${safetyMd}`} />;
}
