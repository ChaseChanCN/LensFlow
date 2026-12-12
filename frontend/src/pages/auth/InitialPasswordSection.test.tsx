import { beforeEach, expect, it, vi } from 'vitest'
import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { InitialPasswordSection } from './InitialPasswordSection'
import { getPasswordStatus, requestInitializationCode, initializePassword } from '@/api/passwordInitialization'
import { useAuthStore } from '@/stores/auth'

vi.mock('@/api/passwordInitialization', () => ({ getPasswordStatus:vi.fn(), requestInitializationCode:vi.fn(), initializePassword:vi.fn() }))
const available = { has_password:false,can_initialize:true,sms_available:true,masked_phone:'138****0000' }
const challenge = { challenge_id:'a'.repeat(32),action_proof:'b'.repeat(64),expires_in:300,resend_after:60,delivery_status:'accepted' as const }
beforeEach(() => {
  vi.resetAllMocks()
  useAuthStore.getState().setSession({id:8,name:'测试账户',role:'client',email:null,created_at:''},'fixture-session')
  vi.mocked(getPasswordStatus).mockResolvedValue(available)
  vi.mocked(requestInitializationCode).mockResolvedValue(challenge)
  vi.mocked(initializePassword).mockResolvedValue({initialized:true})
})
function setup() {
  render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false,gcTime:0}}})}><InitialPasswordSection /></QueryClientProvider>)
  return userEvent.setup()
}
async function complete(user:ReturnType<typeof userEvent.setup>, password='new-fixture-password', confirmation=password) {
  await user.type(await screen.findByLabelText('设密短信验证码'),'123456')
  await user.type(screen.getByLabelText('首次设置登录密码'),password)
  await user.type(screen.getByLabelText('确认首次登录密码'),confirmation)
  await user.click(screen.getByRole('button',{name:'确认首次设置密码'}))
}
it('keeps password setup unavailable when SMS is closed and never sends automatically',async()=>{
  vi.mocked(getPasswordStatus).mockResolvedValue({...available,sms_available:false})
  setup()
  expect(await screen.findByText(/短信验证当前不可用/)).toBeInTheDocument()
  expect(screen.getByRole('button',{name:'获取设密验证码'})).toBeDisabled()
  expect(requestInitializationCode).not.toHaveBeenCalled()
})
it('does not offer to overwrite an existing password',async()=>{
  vi.mocked(getPasswordStatus).mockResolvedValue({...available,has_password:true,can_initialize:false})
  setup()
  expect(await screen.findByText(/已设置登录密码，可使用手机号与密码登录/)).toBeInTheDocument()
  expect(screen.queryByRole('button',{name:'获取设密验证码'})).not.toBeInTheDocument()
})
it('uses the authenticated fixed phone action and clears entered secrets after first setup',async()=>{
  const user=setup()
  await user.click(await screen.findByRole('button',{name:'获取设密验证码'}))
  expect(requestInitializationCode).toHaveBeenCalledWith(expect.any(AbortSignal))
  expect(screen.getByRole('button',{name:/秒后可重发/})).toBeDisabled()
  await complete(user)
  expect(initializePassword).toHaveBeenCalledWith({challenge_id:challenge.challenge_id,action_proof:challenge.action_proof,code:'123456',new_password:'new-fixture-password',confirm_password:'new-fixture-password'},expect.any(AbortSignal))
  expect(await screen.findByText(/登录密码已设置。可退出后/)).toBeInTheDocument()
  expect(screen.queryByLabelText('首次设置登录密码')).not.toBeInTheDocument()
})
it('rejects mismatched passwords and UTF-8 values above bcrypt byte capacity before submission',async()=>{
  const user=setup();await user.click(await screen.findByRole('button',{name:'获取设密验证码'}))
  await complete(user,'first-fixture-password','different-fixture-password')
  expect(await screen.findByRole('alert')).toHaveTextContent('两次输入的密码不一致')
  expect(initializePassword).not.toHaveBeenCalled()
  await user.clear(screen.getByLabelText('首次设置登录密码'));await user.clear(screen.getByLabelText('确认首次登录密码'))
  const oversized='汉'.repeat(25)
  await user.type(screen.getByLabelText('首次设置登录密码'),oversized);await user.type(screen.getByLabelText('确认首次登录密码'),oversized)
  await user.click(screen.getByRole('button',{name:'确认首次设置密码'}))
  expect(await screen.findByRole('alert')).toHaveTextContent('最多 72 个 UTF-8 字节')
  expect(initializePassword).not.toHaveBeenCalled()
})
it('preserves an uncertain send as uncertain without automatically requesting another message',async()=>{
  vi.mocked(requestInitializationCode).mockResolvedValue({...challenge,delivery_status:'unknown'})
  const user=setup();await user.click(await screen.findByRole('button',{name:'获取设密验证码'}))
  expect(await screen.findByText(/短信发送结果未确认，可能已送达/)).toBeInTheDocument()
  expect(screen.getByLabelText('设密短信验证码')).toBeInTheDocument()
  expect(requestInitializationCode).toHaveBeenCalledTimes(1)
})
it('cancels account changes and prevents a late successful response from marking another account initialized',async()=>{
  let finish!: (value:{initialized:true})=>void
  vi.mocked(initializePassword).mockImplementation(()=>new Promise(resolve=>{finish=resolve}))
  const user=setup();await user.click(await screen.findByRole('button',{name:'获取设密验证码'}));await complete(user)
  await waitFor(()=>expect(initializePassword).toHaveBeenCalled())
  const signal=vi.mocked(initializePassword).mock.calls[0][1]!
  act(()=>useAuthStore.getState().setSession({id:9,name:'另一个账户',role:'client',email:null,created_at:''},'another-fixture-session'))
  await act(async()=>{finish({initialized:true});await Promise.resolve()})
  expect(signal.aborted).toBe(true)
  expect(await screen.findByRole('button',{name:'获取设密验证码'})).toBeInTheDocument()
  expect(screen.queryByText(/登录密码已设置。可退出后/)).not.toBeInTheDocument()
  expect(screen.queryByLabelText('首次设置登录密码')).not.toBeInTheDocument()
})
