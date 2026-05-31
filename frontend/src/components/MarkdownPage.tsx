import ReactMarkdown from "react-markdown";

type MarkdownPageProps = {
  markdown: string;
};

export default function MarkdownPage({ markdown }: MarkdownPageProps) {
  return (
    <article className="content-wrap markdown-page">
      <ReactMarkdown>{markdown}</ReactMarkdown>
    </article>
  );
}
