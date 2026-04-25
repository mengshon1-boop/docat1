import React from 'react';
import { createBrowserRouter, RouterProvider } from 'react-router-dom'
import { AuthProvider } from './data-providers/AuthProvider'
import { ConfigDataProvider } from './data-providers/ConfigDataProvider'
import { MessageBannerProvider } from './data-providers/MessageBannerProvider'
import { ProjectDataProvider } from './data-providers/ProjectDataProvider'
import { SearchProvider } from './data-providers/SearchProvider'
import { StatsDataProvider } from './data-providers/StatsDataProvider'
import Admin from './pages/Admin'
import Claim from './pages/Claim'
import Compare from './pages/Compare'
import Delete from './pages/Delete'
import Docs from './pages/Docs'
import Help from './pages/Help'
import History from './pages/History'
import Home from './pages/Home'
import Login from './pages/Login'
import NotFound from './pages/NotFound'
import Upload from './pages/Upload'

function App(): React.JSX.Element {
  const router = createBrowserRouter([
    {
      path: '/',
      errorElement: <NotFound />,
      children: [
        {
          path: '',
          element: <Home />
        },
        {
          path: 'login',
          element: <Login />
        },
        {
          path: 'admin',
          element: <Admin />
        },
        {
          path: 'upload',
          element: <Upload />
        },
        {
          path: 'claim',
          element: <Claim />
        },
        {
          path: 'delete',
          element: <Delete />
        },
        {
          path: 'help',
          element: <Help />
        },
        {
          path: ':project',
          children: [
            {
              path: '',
              element: <Docs />
            },
            {
              path: 'history',
              element: <History />
            },
            {
              path: 'compare/:versionOld/:versionNew',
              element: <Compare />
            },
            {
              path: ':version',
              children: [
                {
                  path: '',
                  element: <Docs />
                },
                {
                  path: '*',
                  element: <Docs />
                }
              ]
            }
          ]
        }
      ]
    }
  ])

  return (
    <div className="App">
      <MessageBannerProvider>
        <AuthProvider>
          <ConfigDataProvider>
            <ProjectDataProvider>
              <StatsDataProvider>
                <SearchProvider>
                  <RouterProvider router={router} />
                </SearchProvider>
              </StatsDataProvider>
            </ProjectDataProvider>
          </ConfigDataProvider>
        </AuthProvider>
      </MessageBannerProvider>
    </div>
  )
}

export default App
