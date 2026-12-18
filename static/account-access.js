const params = new URLSearchParams(location.hash.slice(1))
const token = params.get('token_hash')
const kind = params.get('type')
const mode = token && kind === 'recovery' ? 'reset' : token && kind === 'email' ? 'confirm' : 'recover'
history.replaceState(null, '', location.pathname)

const form = document.querySelector('#account-form')
const submit = document.querySelector('#submit')
const message = document.querySelector('#message')
const email = form.elements.email
const password = form.elements.password
if (mode !== 'recover') {
  document.querySelector('#email-field').hidden = true
  email.disabled = true
  document.querySelector('#title').textContent = mode === 'confirm' ? 'Confirm your email' : 'Choose a new password'
  submit.textContent = mode === 'confirm' ? 'Confirm email' : 'Update password'
}
if (mode === 'reset') {
  document.querySelector('#password-field').hidden = false
  password.disabled = false
  password.required = true
}
form.addEventListener('submit', async event => {
  event.preventDefault()
  submit.disabled = true
  message.textContent = ''
  const payload = mode === 'recover' ? {email: email.value} : {token_hash: token}
  if (mode === 'reset') payload.password = password.value
  try {
    const response = await fetch('/api/auth/' + mode, {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload),
    })
    if (!response.ok) throw new Error('The request could not be completed. Try again or request a new link.')
    form.reset()
    message.textContent = mode === 'recover' ? 'If this email has an account, a reset link will arrive shortly.'
      : 'Account updated. Return to sign in.'
  } catch (error) {
    message.textContent = error.message
    submit.disabled = false
  }
})
