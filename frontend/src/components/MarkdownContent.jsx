import { Fragment } from 'react'

function renderInline(text, keyPrefix) {
  const token = /(\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)|\*\*(.+?)\*\*|`([^`]+)`|\*([^*]+)\*)/g
  const nodes = []
  let cursor = 0, match, index = 0
  while ((match = token.exec(text)) !== null) {
    if (match.index > cursor) nodes.push(<Fragment key={`${keyPrefix}-text-${index++}`}>{text.slice(cursor, match.index)}</Fragment>)
    if (match[2] && match[3]) {
      try {
        const url = new URL(match[3])
        if (url.protocol === 'http:' || url.protocol === 'https:') nodes.push(<a key={`${keyPrefix}-link-${index++}`} href={url.href} target="_blank" rel="noreferrer noopener nofollow">{match[2]}</a>)
        else nodes.push(match[2])
      } catch { nodes.push(match[2]) }
    } else if (match[4]) nodes.push(<strong key={`${keyPrefix}-strong-${index++}`}>{match[4]}</strong>)
    else if (match[5]) nodes.push(<code key={`${keyPrefix}-code-${index++}`}>{match[5]}</code>)
    else if (match[6]) nodes.push(<em key={`${keyPrefix}-em-${index++}`}>{match[6]}</em>)
    cursor = token.lastIndex
  }
  if (cursor < text.length) nodes.push(<Fragment key={`${keyPrefix}-tail`}>{text.slice(cursor)}</Fragment>)
  return nodes
}

export default function MarkdownContent({ children, className = '' }) {
  const lines = String(children || '').replace(/\r\n?/g, '\n').split('\n')
  const blocks = []
  let list = null
  const closeList = () => { if (list) { blocks.push(list); list = null } }
  lines.forEach((raw, index) => {
    const line = raw.trimEnd(), trimmed = line.trim()
    if (!trimmed) { closeList(); return }
    const heading = trimmed.match(/^(#{1,6})\s+(.+)$/)
    if (heading) { closeList(); blocks.push({ type: 'heading', level: Math.min(4, heading[1].length), text: heading[2], key: `heading-${index}` }); return }
    const bullet = trimmed.match(/^[-*+]\s+(.+)$/)
    const ordered = trimmed.match(/^\d+[.)]\s+(.+)$/)
    if (bullet || ordered) {
      const type = bullet ? 'ul' : 'ol'
      if (!list || list.type !== type) { closeList(); list = { type, items: [], key: `list-${index}` } }
      list.items.push({ text: (bullet || ordered)[1], key: `item-${index}` })
      return
    }
    closeList()
    const quote = trimmed.match(/^>\s?(.*)$/)
    blocks.push({ type: quote ? 'quote' : 'paragraph', text: quote ? quote[1] : trimmed, key: `paragraph-${index}` })
  })
  closeList()
  return <div className={`markdown-content ${className}`.trim()}>{blocks.map(block => {
    if (block.type === 'heading') {
      const Tag = `h${block.level}`
      return <Tag key={block.key}>{renderInline(block.text, block.key)}</Tag>
    }
    if (block.type === 'ul' || block.type === 'ol') {
      const Tag = block.type
      return <Tag key={block.key}>{block.items.map(item => <li key={item.key}>{renderInline(item.text, item.key)}</li>)}</Tag>
    }
    if (block.type === 'quote') return <blockquote key={block.key}>{renderInline(block.text, block.key)}</blockquote>
    return <p key={block.key}>{renderInline(block.text, block.key)}</p>
  })}</div>
}
