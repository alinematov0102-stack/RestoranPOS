import fs from 'node:fs'
import path from 'node:path'

function walk(dir) {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) =>
    entry.isDirectory() ? walk(path.join(dir, entry.name)) : [path.join(dir, entry.name)],
  )
}

const files = walk('mobile/lib').filter((file) => file.endsWith('.dart'))
let problems = 0

for (const file of files) {
  const src = fs.readFileSync(file, 'utf8')
  const stack = []
  let i = 0
  let line = 1
  let state = 'code'
  let quote = ''

  while (i < src.length) {
    const c = src[i]
    const next = src[i + 1]
    if (c === '\n') line += 1

    if (state === 'line') {
      if (c === '\n') state = 'code'
      i += 1
      continue
    }
    if (state === 'block') {
      if (c === '*' && next === '/') {
        state = 'code'
        i += 2
        continue
      }
      i += 1
      continue
    }
    if (state === 'string') {
      if (c === '\\') {
        i += 2
        continue
      }
      if (c === quote) state = 'code'
      i += 1
      continue
    }
    if (c === '/' && next === '/') {
      state = 'line'
      i += 2
      continue
    }
    if (c === '/' && next === '*') {
      state = 'block'
      i += 2
      continue
    }
    if (c === "'" || c === '"') {
      state = 'string'
      quote = c
      i += 1
      continue
    }
    if ('([{'.includes(c)) stack.push({ c, line })
    else if (')]}'.includes(c)) {
      const top = stack.pop()
      const expected = { ')': '(', ']': '[', '}': '{' }[c]
      if (!top || top.c !== expected) {
        console.log(`${file}:${line} unmatched ${c}`)
        problems += 1
        break
      }
    }
    i += 1
  }
  if (stack.length) {
    console.log(`${file}: unclosed ${stack.map((item) => `${item.c}@${item.line}`).join(', ')}`)
    problems += 1
  }
}

console.log(problems ? `${problems} balance problems` : `Balanced: ${files.length} Dart files`)
process.exit(problems ? 1 : 0)
