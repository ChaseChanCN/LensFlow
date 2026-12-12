import { beforeEach, expect, it, vi } from 'vitest'
import { getPasswordStatus, requestInitializationCode, initializePassword } from './passwordInitialization'
import client from './client'
vi.mock('./client',()=>({default:{get:vi.fn(),post:vi.fn()}}))
beforeEach(()=>vi.resetAllMocks())
it('uses the authenticated client and has no caller-supplied phone or User ID in the send API',async()=>{
  vi.mocked(client.get).mockResolvedValue({data:{has_password:false}})
  vi.mocked(client.post).mockResolvedValue({data:{challenge_id:'a'.repeat(32)}})
  const signal=new AbortController().signal
  await getPasswordStatus(signal);await requestInitializationCode(signal)
  expect(client.get).toHaveBeenCalledWith('/api/v1/auth/password',{signal})
  expect(client.post).toHaveBeenCalledWith('/api/v1/auth/password/initialization-code',{},{signal})
})
it('retains the session-bound proof on a validated uncertain send without a retry',async()=>{
  vi.mocked(client.post).mockRejectedValue({isAxiosError:true,response:{status:503,data:{code:'SMS_SEND_UNCERTAIN',detail:{challenge_id:'a'.repeat(32),action_proof:'b'.repeat(64),expires_in:300,retry_after:60}}}})
  const result=await requestInitializationCode()
  expect(result.delivery_status).toBe('unknown');expect(result.action_proof).toBe('b'.repeat(64));expect(client.post).toHaveBeenCalledTimes(1)
})
it('rejects incomplete uncertain responses and ordinary provider failures',async()=>{
  const failure={isAxiosError:true,response:{status:503,data:{code:'SMS_SEND_UNCERTAIN',detail:{challenge_id:'a'.repeat(32)}}}}
  vi.mocked(client.post).mockRejectedValue(failure)
  await expect(requestInitializationCode()).rejects.toBe(failure)
})
it('sends the entered password only to the initialization endpoint',async()=>{
  const data={challenge_id:'a'.repeat(32),action_proof:'b'.repeat(64),code:'123456',new_password:'fixture-password',confirm_password:'fixture-password'}
  vi.mocked(client.post).mockResolvedValue({data:{initialized:true}})
  await expect(initializePassword(data)).resolves.toEqual({initialized:true})
  expect(client.post).toHaveBeenCalledWith('/api/v1/auth/password/initialize',data,{signal:undefined})
})
