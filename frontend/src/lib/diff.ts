export interface DiffOp {
  type: 'equal' | 'insert' | 'delete'
  text: string
}

const tokenize = (text: string) => text.match(/\s+|[^\s]+/g) ?? []

/** Word-level diff (longest common subsequence), good enough for passage-sized text. */
export function diffWords(a: string, b: string): DiffOp[] {
  const A = tokenize(a)
  const B = tokenize(b)
  const n = A.length
  const m = B.length

  const dp: Uint32Array[] = Array.from({ length: n + 1 }, () => new Uint32Array(m + 1))
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      dp[i][j] = A[i] === B[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1])
    }
  }

  const ops: DiffOp[] = []
  const push = (type: DiffOp['type'], text: string) => {
    const last = ops[ops.length - 1]
    if (last && last.type === type) last.text += text
    else ops.push({ type, text })
  }

  let i = 0
  let j = 0
  while (i < n && j < m) {
    if (A[i] === B[j]) {
      push('equal', A[i])
      i++
      j++
    } else if (dp[i + 1][j] >= dp[i][j + 1]) {
      push('delete', A[i])
      i++
    } else {
      push('insert', B[j])
      j++
    }
  }
  while (i < n) {
    push('delete', A[i])
    i++
  }
  while (j < m) {
    push('insert', B[j])
    j++
  }
  return ops
}
