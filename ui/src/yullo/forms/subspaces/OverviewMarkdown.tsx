import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { safeUrl } from '../../components/generative-ui/shared/safeUrl';

export function OverviewMarkdown({ text, className = '' }: { text: string; className?: string }) {
  return <div className={`space-y-3 break-words leading-relaxed ${className}`}>
    <ReactMarkdown skipHtml remarkPlugins={[remarkGfm]} urlTransform={url => safeUrl(url, true) || ''} components={{
      h1: ({ children }) => <h3 className="pt-2 text-lg font-semibold">{children}</h3>,
      h2: ({ children }) => <h3 className="pt-2 text-lg font-semibold">{children}</h3>,
      h3: ({ children }) => <h4 className="pt-1 font-semibold">{children}</h4>,
      p: ({ children }) => <p className="whitespace-pre-wrap">{children}</p>,
      ul: ({ children }) => <ul className="list-disc space-y-1 pl-6">{children}</ul>,
      ol: ({ children }) => <ol className="list-decimal space-y-1 pl-6">{children}</ol>,
      a: ({ href, children }) => href ? <a href={href} target="_blank" rel="noopener noreferrer" className="underline underline-offset-4">{children}</a> : <span>{children}</span>,
      // Overview text must not load arbitrary remote images.
      img: () => null,
      blockquote: ({ children }) => <blockquote className="border-l-2 border-current pl-3">{children}</blockquote>,
      pre: ({ children }) => <pre className="overflow-x-auto rounded-lg border border-current/20 p-3 text-sm">{children}</pre>,
      table: ({ children }) => <div className="overflow-x-auto"><table className="w-full border-collapse text-sm">{children}</table></div>,
      th: ({ children }) => <th className="border border-current/20 p-2 text-left">{children}</th>,
      td: ({ children }) => <td className="border border-current/20 p-2">{children}</td>,
    }}>{text}</ReactMarkdown>
  </div>;
}
