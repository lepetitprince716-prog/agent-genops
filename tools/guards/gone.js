// While a script waits, the person can put the sheet away: `desk.sheet` is null then. Whoever goes on after an await asks for it again.
const isSheet = node => node?.type === 'MemberExpression' && node.object.type === 'Identifier' && node.object.name === 'desk' && node.property.name === 'sheet'
const ASKS = /!desk\.sheet|desk\.sheet(?:\?\.|\?\?|\s*(?:\)|&&|\?(?!\.)|[!=]==?))/

module.exports = {
  meta: { type: 'problem', schema: [] },
  create(context) {
    const { sourceCode } = context, ways = []
    const enters = node => ways.push({ node, waited: null }), leaves = () => ways.pop()
    return {
      ':function': enters, ':function:exit': leaves,
      'AwaitExpression:exit'(node) { if (ways.length) ways.at(-1).waited = node.range[1] },
      MemberExpression(node) {
        const way = ways.at(-1)
        if (!isSheet(node.object) || node.optional || !way?.waited || node.range[0] < way.waited) return
        if (!ASKS.test(sourceCode.text.slice(way.waited, node.range[0]))) context.report({ node, message: 'the sheet may have been put away while this waited: ask for desk.sheet again' })
      },
    }
  },
}
