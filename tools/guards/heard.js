// `ask` of server.js never throws: a refusal comes back as `ok: false`. Whoever takes only the good answer leaves an empty place that nobody can explain.
const SAID = 'nothing happens here when the answer is no: tell it, or say behind `-- ` why silence is right'
const TELLS = new Set(['trouble', 'closed'])

module.exports = {
  meta: { type: 'problem', schema: [] },
  create(context) {
    const { sourceCode } = context, asks = new Set()
    const uses = (scopeOf, name) => sourceCode.getDeclaredVariables(scopeOf).find(one => one.name === name)?.references.filter(one => one.isRead()).map(one => one.identifier) ?? []
    const decides = node => {
      while (node.parent.type === 'LogicalExpression') node = node.parent
      const up = node.parent
      if (up.type === 'UnaryExpression') return up.operator === '!'
      if (up.type === 'IfStatement' || up.type === 'ConditionalExpression') return up.test !== node || Boolean(up.alternate)
      return up.type !== 'ExpressionStatement'
    }
    const hears = (pattern, scopeOf) => {
      if (!pattern) return false
      if (pattern.type === 'Identifier') {
        return uses(scopeOf, pattern.name).some(one => {
          const up = one.parent
          if (up.type !== 'MemberExpression' || up.object !== one) return true // handed on as a whole
          return TELLS.has(up.property.name) || up.property.name === 'ok' && decides(up)
        })
      }
      if (pattern.type !== 'ObjectPattern') return true
      return pattern.properties.some(one => one.type !== 'Property' || TELLS.has(one.key.name) || one.key.name === 'ok' && uses(scopeOf, one.value.name).some(decides))
    }
    const heard = call => {
      let node = call
      while (['AwaitExpression', 'LogicalExpression', 'ConditionalExpression', 'ChainExpression'].includes(node.parent.type)) node = node.parent
      const up = node.parent
      if (up.type === 'MemberExpression' && up.property.name === 'then') {
        const [then] = up.parent.arguments
        return !/Function/.test(then?.type) || hears(then.params[0], then)
      }
      if (up.type === 'MemberExpression') return TELLS.has(up.property.name) || up.property.name === 'ok' && decides(up)
      if (up.type === 'VariableDeclarator') return hears(up.id, up)
      return up.type !== 'ExpressionStatement'
    }
    return {
      ImportDeclaration(node) {
        if (/(^|\/)server\.js$/.test(node.source.value)) for (const one of node.specifiers) if (one.imported?.name === 'ask') asks.add(one.local.name)
      },
      CallExpression(node) { if (node.callee.type === 'Identifier' && asks.has(node.callee.name) && !heard(node)) context.report({ node, message: SAID }) },
    }
  },
}
