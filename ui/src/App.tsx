import { SpaceRouteBoundary } from './yullo/components/SpaceRouteBoundary'
import { lazy, Suspense, useEffect } from 'react'
import { BrowserRouter, Routes, Route, Navigate, useParams, useLocation } from 'react-router-dom'
import { API_CONFIG } from './config/api'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Layout } from './components/layout/Layout'
import { DynamicHome, DynamicLogin, DynamicHowItWorks, DynamicPricing } from './screens/home/ThemeSwitcher'
import { NotFound } from './screens/NotFound'
import { ForgotPassword } from './screens/ForgotPassword'
import { ResetPassword } from './screens/ResetPassword'
import { SlugResolver } from './SlugResolver'
import { VerifyEmail } from './screens/VerifyEmail'
import {
  AboutPage, WhatWeDoPage, FeaturesPage,
  PrivacyPage, TermsPage, CookiesPage, ContactPage, SecurityPage,
} from './screens/StaticPage'
import { useAppStore } from './store/useAppStore'

import { apiClient } from './api/client'
import { SiteTracker } from './yullo/analytics/SiteTracker'
import { RouteSeo } from './lib/RouteSeo'
import { DataSourceFeatureGuard } from './features/data-sources/DataSourceFeatureGuard'
import { YulloPrivateRoute } from './yullo/providers/YulloPrivateRoute'
import { isYulloHostname, yulloLandingPath } from './yullo/config'
import { guideLinks, profileGuidePath } from './yullo/config/publicPages'

const Dashboard = lazy(() => import('./screens/Dashboard').then(module => ({ default: module.Dashboard })))
const Agents = lazy(() => import('./screens/Agents').then(module => ({ default: module.Agents })))
const KnowledgeBase = lazy(() => import('./screens/KnowledgeBase').then(module => ({ default: module.KnowledgeBase })))
const Analytics = lazy(() => import('./screens/Analytics').then(module => ({ default: module.Analytics })))
const Evaluations = lazy(() => import('./screens/Evaluations').then(module => ({ default: module.Evaluations })))
const Settings = lazy(() => import('./screens/Settings').then(module => ({ default: module.Settings })))
const Integrations = lazy(() => import('./screens/Integrations').then(module => ({ default: module.Integrations })))
const SuperAdmin = lazy(() => import('./screens/SuperAdmin').then(module => ({ default: module.SuperAdmin })))
const DataSourceSetup = lazy(() => import('./screens/DataSourceSetup').then(module => ({ default: module.DataSourceSetup })))
const CustomerChat = lazy(() => import('./screens/CustomerChat').then(module => ({ default: module.CustomerChat })))
const Inbox = lazy(() => import('./screens/Inbox').then(module => ({ default: module.Inbox })))
const TestChat = lazy(() => import('./screens/TestChat').then(module => ({ default: module.TestChat })))
const EmbedWidget = lazy(() => import('./screens/EmbedWidget').then(module => ({ default: module.EmbedWidget })))
const ChatbotProfile = lazy(() => import('./screens/ChatbotProfile').then(module => ({ default: module.ChatbotProfile })))
const OnboardingWizard = lazy(() => import('./screens/OnboardingWizard').then(module => ({ default: module.OnboardingWizard })))
const YulloLanding = lazy(() => import('./yullo/screens/YulloLanding').then(module => ({ default: module.YulloLanding })))
const YulloLandingOriginal = lazy(() => import('./yullo/screens/YulloLandingOriginal').then(module => ({ default: module.YulloLandingOriginal })))
const YulloProfileGuides = lazy(() => import('./yullo/screens/YulloProfileGuides'))
const YulloInfo = lazy(() => import('./yullo/screens/YulloInfo').then(module => ({ default: module.YulloInfo })))
const YulloExplore = lazy(() => import('./yullo/screens/YulloExplore').then(module => ({ default: module.YulloExplore })))
const YulloAuth = lazy(() => import('./yullo/screens/YulloAuth').then(module => ({ default: module.YulloAuth })))
const YulloAccount = lazy(() => import('./yullo/screens/YulloAccount').then(module => ({ default: module.YulloAccount })))
const YulloHome = lazy(() => import('./yullo/screens/YulloHome').then(module => ({ default: module.YulloHome })))
const PublicYulloLink = lazy(() => import('./yullo/screens/public/PublicYulloLink').then(module => ({ default: module.PublicYulloLink })))
const loadSpaceAdmin = () => Promise.all([
  import('./yullo/screens/SpaceDashboard'),
  import('./yullo/screens/SpaceConversations'),
])
const SpaceDashboard = lazy(async () => ({ default: (await loadSpaceAdmin())[0].SpaceDashboard }))
const SpaceConversations = lazy(async () => ({ default: (await loadSpaceAdmin())[1].default }))
const NewSpaceScreen = lazy(() => import('./yullo/screens/NewSpaceScreen').then(module => ({ default: module.NewSpaceScreen })))
const IdentityFormScreen = lazy(() => import('./yullo/screens/identity/IdentityFormScreen').then(module => ({ default: module.IdentityFormScreen })))
const AuraKnowledgeScreen = lazy(() => import('./yullo/screens/knowledge/AuraKnowledgeScreen').then(module => ({ default: module.AuraKnowledgeScreen })))
const AppearanceScreen = lazy(() => import('./yullo/screens/appearance/AppearanceScreen').then(module => ({ default: module.AppearanceScreen })))

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 30000, retry: 1 },
  },
})

function PrivateRoute({ children }: { children: React.ReactNode }) {
  const { token, onboardingComplete } = useAppStore()
  if (!token) return <Navigate to="/app/login" replace />
  if (!onboardingComplete) return <Navigate to="/app/onboarding" replace />
  return <>{children}</>
}

// Back-compat: old /s/:slug links redirect to the new root /:slug (query preserved)
function LegacyChatRedirect() {
  const { slug } = useParams<{ slug: string }>()
  const { search } = useLocation()
  return <Navigate to={`/${slug ?? ''}${search}`} replace />
}

function YulloPreviewRedirect({ to }: { to?: string }) {
  const { search, hash } = useLocation()
  return <Navigate replace to={{ pathname: to ?? yulloLandingPath(), search, hash }} />
}

export default function App() {
  const { themeMode, fontSize, setBackendStatus, setActiveHomepage, setHomepageSectionsPlatformEnabled, dashboardTheme } = useAppStore()

  // Fetch active homepage on mount
  useEffect(() => {
    fetch(`${API_CONFIG.baseURL}/api/v1/super-admin/settings/public`)
      .then(r => r.json())
      .then(d => {
        if (d.active_homepage) {
          setActiveHomepage(d.active_homepage)
        }
        setHomepageSectionsPlatformEnabled(!!d.homepage_sections_platform_enabled)
      })
      .catch(() => { })
  }, [setActiveHomepage, setHomepageSectionsPlatformEnabled])

  // Restore theme mode class on mount
  useEffect(() => {
    document.documentElement.classList.remove('dark', 'beige', 'dark-beige')
    if (themeMode === 'dark') document.documentElement.classList.add('dark')
    if (themeMode === 'beige') document.documentElement.classList.add('beige')
    if (themeMode === 'dark-beige') document.documentElement.classList.add('dark-beige')
  }, [themeMode])

  // Apply dashboard theme accent color
  useEffect(() => {
    document.documentElement.setAttribute('data-dashboard-theme', dashboardTheme || 'violet')
  }, [dashboardTheme])

  // Apply persisted font size on mount
  useEffect(() => {
    import('./config/typography').then(({ typography }) => {
      document.documentElement.style.fontSize = `${typography.fontSizes[fontSize]}px`
    })
  }, [fontSize])

  // Poll backend health
  useEffect(() => {
    const check = async () => {
      try { await apiClient.healthCheck(); setBackendStatus('connected') }
      catch { setBackendStatus('disconnected') }
    }
    check()
    const id = setInterval(check, 30000)
    return () => clearInterval(id)
  }, [setBackendStatus])

  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <RouteSeo />
        {isYulloHostname() && <SiteTracker />}
        <Suspense fallback={<div className="flex min-h-screen items-center justify-center text-sm text-gray-500">Loading…</div>}><Routes>
          {/* ── Marketing / landing (root namespace, reserved) ── */}
          <Route path="/" element={<DynamicHome />} />
          <Route path="/about" element={isYulloHostname() ? <YulloInfo page="about" /> : <AboutPage />} />
          <Route path="/what-we-do" element={isYulloHostname() ? <YulloInfo page="manifesto" /> : <WhatWeDoPage />} />
          <Route path="/how-it-works" element={<DynamicHowItWorks />} />
          <Route path="/features" element={<FeaturesPage />} />
          <Route path="/pricing" element={<DynamicPricing />} />
          <Route path="/privacy" element={isYulloHostname() ? <YulloInfo page="privacy" /> : <PrivacyPage />} />
          <Route path="/terms" element={isYulloHostname() ? <YulloInfo page="terms" /> : <TermsPage />} />
          <Route path="/cookies" element={<CookiesPage />} />
          <Route path="/contact" element={isYulloHostname() ? <YulloInfo page="contact" /> : <ContactPage />} />
          <Route path="/security" element={<SecurityPage />} />

          {/* ── App (authenticated product) under /app/* ── */}
          <Route path="/app/onboarding" element={<OnboardingWizard />} />
          <Route path="/app/login" element={<DynamicLogin />} />
          <Route path="/app/forgot-password" element={<ForgotPassword />} />
          <Route path="/app/reset-password" element={<ResetPassword />} />
          <Route path="/app/verify-email" element={<VerifyEmail />} />
          <Route path="/app/dashboard" element={<PrivateRoute><Layout><Dashboard /></Layout></PrivateRoute>} />
          <Route path="/app/chat" element={<PrivateRoute><Navigate to="/app/agents/test" replace /></PrivateRoute>} />
          <Route path="/app/agents" element={<PrivateRoute><Layout><Agents /></Layout></PrivateRoute>} />
          <Route path="/app/agents/datasource" element={<PrivateRoute><Layout><DataSourceFeatureGuard><DataSourceSetup /></DataSourceFeatureGuard></Layout></PrivateRoute>} />
          <Route path="/app/agents/test" element={<PrivateRoute><Layout><TestChat /></Layout></PrivateRoute>} />
          <Route path="/app/data-sources" element={<PrivateRoute><Layout><DataSourceFeatureGuard><DataSourceSetup /></DataSourceFeatureGuard></Layout></PrivateRoute>} />
          <Route path="/app/inbox" element={<PrivateRoute><Layout><Inbox /></Layout></PrivateRoute>} />
          <Route path="/app/knowledge-base" element={<PrivateRoute><Layout><KnowledgeBase /></Layout></PrivateRoute>} />
          <Route path="/app/analytics" element={<PrivateRoute><Layout><Analytics /></Layout></PrivateRoute>} />
          <Route path="/app/evaluations" element={<PrivateRoute><Layout><Evaluations /></Layout></PrivateRoute>} />
          <Route path="/app/integrations" element={<PrivateRoute><Layout><Integrations /></Layout></PrivateRoute>} />
          <Route path="/app/settings" element={<PrivateRoute><Layout><Settings /></Layout></PrivateRoute>} />
          <Route path="/app/embed-widget" element={<PrivateRoute><Layout><EmbedWidget /></Layout></PrivateRoute>} />
          <Route path="/app/chatbot-ui" element={<PrivateRoute><Layout><ChatbotProfile view="ui" /></Layout></PrivateRoute>} />
          <Route path="/app/chatbot-profile" element={<PrivateRoute><Layout><ChatbotProfile view="branding" /></Layout></PrivateRoute>} />
          <Route path="/app/super-admin" element={<SuperAdmin />} />
          {/* Bare /app → dashboard */}
          <Route path="/app" element={<Navigate to="/app/dashboard" replace />} />

          {/* ── Back-compat: old /s/:slug → /:slug ── */}
          <Route path="/s/:slug" element={<LegacyChatRedirect />} />

          {/* ── SlugResolver handles routing to either Yullo Public Link or CustomerChat ── */}
          <Route 
            path="/:slug" 
            element={<SlugResolver />}
          />
          <Route 
            path="/:slug/:chatbotSlug" 
            element={<SlugResolver />}
          />

          <Route path="/:slug/*" element={<SlugResolver />} />

          {/* ── Explicit Localhost Routes (for development) ── */}
          <Route path="/yullo/:handle/*" element={<PublicYulloLink />} />
          <Route path="/support247/:slug" element={<CustomerChat />} />

          {/* ── Yullo Isolated Routes ── */}
          <Route path="/yullo" element={<YulloLanding />} />
          <Route path="/yullo_original" element={<YulloLandingOriginal />} />
          <Route path={profileGuidePath} element={<YulloProfileGuides />} />
          <Route path="/yullo2" element={<YulloPreviewRedirect />} />
          <Route path="/yullo2/guides" element={<YulloPreviewRedirect to={profileGuidePath} />} />
          <Route path="/yullo/explore" element={<YulloExplore />} />
          {guideLinks.map(({ key, path }) => <Route key={key} path={path} element={<YulloInfo page={key} />} />)}
          <Route path="/yullo/about" element={<YulloInfo page="about" />} />
          <Route path="/yullo/manifesto" element={<YulloInfo page="manifesto" />} />
          <Route path="/yullo/contact" element={<YulloInfo page="contact" />} />
          <Route path="/yullo/privacy" element={<YulloInfo page="privacy" />} />
          <Route path="/yullo/terms" element={<YulloInfo page="terms" />} />
          <Route path="/yullo/auth" element={<YulloAuth />} />
          <Route path="/yullo/onboarding" element={<YulloPrivateRoute><NewSpaceScreen /></YulloPrivateRoute>} />
          <Route path="/yullo/account" element={<YulloPrivateRoute><YulloAccount /></YulloPrivateRoute>} />
          <Route path="/yullo/home" element={<YulloPrivateRoute><YulloHome /></YulloPrivateRoute>} />
          <Route path="/yullo/home_playful" element={<YulloPrivateRoute><YulloHome layout="home_playful" /></YulloPrivateRoute>} />
          <Route path="/yullo/home2" element={<YulloPrivateRoute><YulloHome layout="home_playful" /></YulloPrivateRoute>} />
          <Route path="/yullo/spaces/new" element={<YulloPrivateRoute><NewSpaceScreen /></YulloPrivateRoute>} />
          <Route path="/yullo/spaces/:spaceId/conversations" element={<YulloPrivateRoute><SpaceRouteBoundary><SpaceConversations /></SpaceRouteBoundary></YulloPrivateRoute>} />
          <Route path="/yullo/spaces/:spaceId/appearance" element={<YulloPrivateRoute><AppearanceScreen /></YulloPrivateRoute>} />
          <Route path="/yullo/spaces/:spaceId/appearance2" element={<YulloPrivateRoute><AppearanceScreen studio /></YulloPrivateRoute>} />
          <Route path="/yullo/spaces/:spaceId" element={<YulloPrivateRoute><SpaceRouteBoundary><SpaceDashboard /></SpaceRouteBoundary></YulloPrivateRoute>}>
            <Route path="identity/edit" element={<IdentityFormScreen />} />
            <Route path="aura-knowledge" element={<AuraKnowledgeScreen />} />
            <Route path="knowledge" element={<AuraKnowledgeScreen />} />
          </Route>

          <Route path="*" element={<NotFound />} />
        </Routes></Suspense>
      </BrowserRouter>
    </QueryClientProvider>
  )
}
