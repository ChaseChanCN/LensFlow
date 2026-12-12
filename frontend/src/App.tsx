import { lazy, Suspense } from 'react'
import { createBrowserRouter, createRoutesFromElements, RouterProvider, Route, Navigate } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { LoginPage } from '@/pages/auth/LoginPage'
import { RegisterPage } from '@/pages/auth/RegisterPage'
import { AccountSecurityPage } from '@/pages/auth/AccountSecurityPage'
import { ProtectedRoute as AuthenticatedRoute } from '@/components/ProtectedRoute'
import { DashboardPage } from '@/pages/photographer/DashboardPage'
import { OrdersPage } from '@/pages/photographer/OrdersPage'
import { OrderDetailPage } from '@/pages/photographer/OrderDetailPage'
import { UploadPage } from '@/pages/photographer/UploadPage'
import { LoadingState } from '@/components/ui'
import { AnalysisResultPage } from '@/pages/photographer/AnalysisResultPage'
import { RetouchPage } from '@/pages/photographer/RetouchPage'
import { BookingDetailPage } from '@/pages/BookingDetailPage'
import { DeliveryPage } from '@/pages/photographer/DeliveryPage'
import { SelectionManagementPage } from '@/pages/business/SelectionManagementPage'
import { CompanyStatusPage } from '@/pages/business/CompanyStatusPage'
import { PlatformCompaniesPage } from '@/pages/business/PlatformCompaniesPage'
import { CompanyMembersPage } from '@/pages/business/CompanyMembersPage'
import { StudioStorefrontPage } from '@/pages/business/StudioStorefrontPage'
import { BookingsPage } from '@/pages/business/BookingsPage'
import { NotFoundPage } from '@/pages/NotFoundPage'
import { LandingPage } from '@/pages/LandingPage'
import { BusinessRoute as ProtectedRoute } from '@/components/business/BusinessRoute'
import { ToastViewport } from '@/components/ui/Toast'
import { useCardCursorGlow } from '@/components/effects/useCardCursorGlow'
import { MaterialScope } from '@/components/material/MaterialScope'
import { AuthQueryBoundary } from '@/components/AuthQueryBoundary'

const queryClient = new QueryClient()
const PhotoLibraryPage = lazy(() => import('@/pages/photographer/PhotoLibraryPage').then(module => ({ default: module.PhotoLibraryPage })))
const PhotoEditorPage = lazy(() => import('@/pages/photographer/PhotoEditorPage').then(module => ({ default: module.PhotoEditorPage })))
const DeliveryLibraryPage = lazy(() => import('@/pages/photographer/DeliveryLibraryPage').then(module => ({ default: module.DeliveryLibraryPage })))
const LightTablePage = lazy(() => import('@/pages/photographer/LightTablePage').then(module => ({ default: module.LightTablePage })))
const DashboardR3Preview = lazy(() => import('@/pages/photographer/DashboardR3Preview').then(module => ({ default: module.DashboardR3Preview })))
const localPreview = import.meta.env.DEV && ['127.0.0.1', 'localhost', '[::1]'].includes(window.location.hostname)
const router = createBrowserRouter(createRoutesFromElements(<>

          {localPreview && <Route path="/dev/dashboard-r3" element={<ProtectedRoute><Suspense fallback={<LoadingState label="正在加载构图预览" />}><DashboardR3Preview /></Suspense></ProtectedRoute>} />}
          {localPreview && <Route path="/dev/dashboard-r2" element={<ProtectedRoute><DashboardPage /></ProtectedRoute>} />}
          <Route path="/orders/:id/delivery-library" element={<ProtectedRoute write><Suspense fallback={<LoadingState label="正在加载交付库"/>}><DeliveryLibraryPage/></Suspense></ProtectedRoute>} />
          <Route path="/delivery-library" element={<ProtectedRoute write><Suspense fallback={<LoadingState label="正在加载交付库"/>}><DeliveryLibraryPage/></Suspense></ProtectedRoute>} />
          <Route path="/" element={<LandingPage />} />
          <Route path="/landing" element={<Navigate to="/" replace />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/account/security" element={<AuthenticatedRoute><AccountSecurityPage /></AuthenticatedRoute>} />
          <Route path="/company/status" element={<ProtectedRoute mode="onboarding"><CompanyStatusPage /></ProtectedRoute>} />
          <Route path="/company/members" element={<ProtectedRoute mode="members"><CompanyMembersPage /></ProtectedRoute>} />
          <Route path="/company/storefront" element={<ProtectedRoute mode="storefront"><StudioStorefrontPage /></ProtectedRoute>} />
          <Route path="/platform/companies" element={<ProtectedRoute mode="platform"><PlatformCompaniesPage /></ProtectedRoute>} />
          <Route path="/bookings" element={<ProtectedRoute><BookingsPage /></ProtectedRoute>} />
          <Route
            path="/bookings/:id"
            element={
              <ProtectedRoute>
                <BookingDetailPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/dashboard"
            element={
              <ProtectedRoute>
                <Suspense fallback={<LoadingState label="正在加载工作台" />}><DashboardR3Preview preview={false} /></Suspense>
              </ProtectedRoute>
            }
          />
          <Route
            path="/orders"
            element={
              <ProtectedRoute>
                <OrdersPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/orders/:id"
            element={
              <ProtectedRoute>
                <OrderDetailPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/orders/:id/upload"
            element={
              <ProtectedRoute write>
                <UploadPage />
              </ProtectedRoute>
            }
          />
          <Route path="/orders/:id/library" element={<ProtectedRoute write><Suspense fallback={<LoadingState label="正在加载照片图库" />}><PhotoLibraryPage /></Suspense></ProtectedRoute>}/>
          <Route path="/orders/:id/light-table" element={<ProtectedRoute write><Suspense fallback={<LoadingState label="正在加载灯箱" />}><LightTablePage /></Suspense></ProtectedRoute>}/>
          <Route
            path="/orders/:id/photos/:photoId/edit"
            element={<ProtectedRoute write><Suspense fallback={<LoadingState label="正在加载修图工作台" />}><PhotoEditorPage /></Suspense></ProtectedRoute>}
          />
          <Route
            path="/orders/:id/analysis"
            element={
              <ProtectedRoute write>
                <AnalysisResultPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/orders/:id/retouch"
            element={
              <ProtectedRoute write>
                <RetouchPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/orders/:id/selection"
            element={
              <ProtectedRoute>
                <SelectionManagementPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/orders/:id/delivery"
            element={
              <ProtectedRoute>
                <DeliveryPage />
              </ProtectedRoute>
            }
          />
          <Route path="/404" element={<NotFoundPage />} />
          <Route path="*" element={<Navigate to="/404" replace />} />

</>))

function App() {
  const cursorGlowRef = useCardCursorGlow<HTMLDivElement>(true)
  return (
    <QueryClientProvider client={queryClient}>
      <AuthQueryBoundary />
      <MaterialScope><div ref={cursorGlowRef} style={{display:'contents'}}>
      <RouterProvider router={router} />
      <ToastViewport />
      </div></MaterialScope>
    </QueryClientProvider>
  )
}

export default App
