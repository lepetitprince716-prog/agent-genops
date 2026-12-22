let slip = null

/** One sentence at the top of the table, with what can be done about it. An answer of `act` takes the sentence's place. */
export function showSlip(text, repairs) {
  if (slip?.dataset.text === text) return
  closeSlip()
  slip = document.createElement('div')
  slip.className = 'underlight-slip'
  slip.dataset.text = text
  slip.setAttribute('role', 'status')
  const said = slip.appendChild(document.createElement('p'))
  said.textContent = text
  for (const [label, act] of repairs) {
    const button = slip.appendChild(document.createElement('button'))
    button.type = 'button'
    button.textContent = label
    button.addEventListener('click', async () => {
      try {
        const answer = await act()
        if (answer) said.textContent = answer
      } catch (error) {
        said.textContent = error.message
      }
    })
  }
  document.body.append(slip)
}

export function closeSlip() {
  slip?.remove()
  slip = null
}
