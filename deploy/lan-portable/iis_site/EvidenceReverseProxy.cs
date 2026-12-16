using System;
using System.Collections.Generic;
using System.Configuration;
using System.Globalization;
using System.IO;
using System.Net;
using System.Net.Security;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using System.Web;

namespace EvidenceReverseProxy
{
    /// <summary>
    /// Zero-dependency ASP.NET 4.x IIS Reverse Proxy for Evidence RAG Portable.
    /// Forwards LAN requests from IIS (e.g. tonghop.p11.bca) to local HTTPS uvicorn
    /// (https://127.0.0.1:8800) with real-time SSE flushing, PDF Range support,
    /// large-upload support, and safe HSTS stripping on plain-HTTP port 80 sites.
    /// </summary>
    public class ProxyHandler : IHttpHandler
    {
        private static readonly HashSet<string> SkipRequestHeaders = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
        {
            "Host",
            "Connection",
            "Keep-Alive",
            "Proxy-Connection",
            "Transfer-Encoding",
            "Upgrade",
            "TE",
            "Trailers",
            "Content-Length",
            "Content-Type",
            "Accept",
            "Accept-Encoding",
            "User-Agent",
            "Referer",
            "If-Modified-Since",
            "Expect",
            "Date",
            "Range"
        };

        private static readonly HashSet<string> SkipResponseHeaders = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
        {
            "Transfer-Encoding",
            "Connection",
            "Keep-Alive",
            "Proxy-Authenticate",
            "Upgrade",
            "Content-Length",
            "Content-Type",
            "Server",
            "X-Powered-By",
            "Date"
        };

        static ProxyHandler()
        {
            try
            {
                // Enable TLS 1.2 (3072) and TLS 1.3 (12288) when supported by the OS/.NET runtime.
                ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12 | (SecurityProtocolType)12288;
            }
            catch
            {
                ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
            }
            ServicePointManager.DefaultConnectionLimit = 256;
            ServicePointManager.Expect100Continue = false;
            ServicePointManager.ServerCertificateValidationCallback = ValidateLoopbackCertificate;
        }

        private static bool ValidateLoopbackCertificate(
            object sender,
            X509Certificate certificate,
            X509Chain chain,
            SslPolicyErrors sslPolicyErrors)
        {
            if (sslPolicyErrors == SslPolicyErrors.None)
            {
                return true;
            }
            HttpWebRequest req = sender as HttpWebRequest;
            if (req != null && req.RequestUri != null && req.RequestUri.IsLoopback)
            {
                return true;
            }
            return false;
        }

        public bool IsReusable
        {
            get { return true; }
        }

        public void ProcessRequest(HttpContext context)
        {
            string backendBase = ConfigurationManager.AppSettings["EvidenceBackendUrl"];
            if (string.IsNullOrEmpty(backendBase))
            {
                backendBase = "https://127.0.0.1:8800";
            }
            backendBase = backendBase.TrimEnd('/');

            string rawUrl = context.Request.RawUrl;
            if (string.IsNullOrEmpty(rawUrl) || !rawUrl.StartsWith("/"))
            {
                rawUrl = "/" + (rawUrl ?? string.Empty);
            }

            string forceHttps = ConfigurationManager.AppSettings["ForceHttpsRedirect"];
            if (!context.Request.IsSecureConnection &&
                string.Equals(forceHttps, "true", StringComparison.OrdinalIgnoreCase))
            {
                string hostHeader = context.Request.Headers["Host"];
                if (string.IsNullOrEmpty(hostHeader))
                {
                    hostHeader = context.Request.Url.Host;
                }
                else
                {
                    int colon = hostHeader.IndexOf(':');
                    if (colon > 0)
                    {
                        hostHeader = hostHeader.Substring(0, colon);
                    }
                }
                context.Response.TrySkipIisCustomErrors = true;
                context.Response.StatusCode = 301;
                context.Response.StatusDescription = "Moved Permanently";
                context.Response.RedirectLocation = "https://" + hostHeader + rawUrl;
                context.Response.End();
                return;
            }

            string targetUrl = backendBase + rawUrl;
            HttpWebRequest backendReq = (HttpWebRequest)WebRequest.Create(targetUrl);
            backendReq.Method = context.Request.HttpMethod;
            backendReq.Proxy = null;
            backendReq.AllowAutoRedirect = false;
            backendReq.KeepAlive = true;
            backendReq.AutomaticDecompression = DecompressionMethods.None;
            backendReq.Timeout = 600000;
            backendReq.ReadWriteTimeout = 600000;
            if (backendReq.RequestUri != null && backendReq.RequestUri.IsLoopback)
            {
                backendReq.ServerCertificateValidationCallback = delegate { return true; };
            }

            if (!string.IsNullOrEmpty(context.Request.ContentType))
            {
                backendReq.ContentType = context.Request.ContentType;
            }
            if (!string.IsNullOrEmpty(context.Request.Headers["Accept"]))
            {
                backendReq.Accept = context.Request.Headers["Accept"];
            }
            if (!string.IsNullOrEmpty(context.Request.UserAgent))
            {
                backendReq.UserAgent = context.Request.UserAgent;
            }
            if (context.Request.UrlReferrer != null)
            {
                backendReq.Referer = context.Request.UrlReferrer.AbsoluteUri;
            }

            string ifMod = context.Request.Headers["If-Modified-Since"];
            DateTime modDt;
            if (!string.IsNullOrEmpty(ifMod) &&
                DateTime.TryParse(ifMod, CultureInfo.InvariantCulture, DateTimeStyles.AdjustToUniversal, out modDt))
            {
                backendReq.IfModifiedSince = modDt;
            }

            string rangeHeader = context.Request.Headers["Range"];
            if (!string.IsNullOrEmpty(rangeHeader))
            {
                TryApplyRangeHeader(backendReq, rangeHeader);
            }

            foreach (string key in context.Request.Headers.AllKeys)
            {
                if (string.IsNullOrEmpty(key) || SkipRequestHeaders.Contains(key))
                {
                    continue;
                }
                string val = context.Request.Headers[key];
                if (val != null)
                {
                    try
                    {
                        backendReq.Headers[key] = val;
                    }
                    catch
                    {
                        // Ignore restricted headers not supported by HttpWebRequest
                    }
                }
            }

            string clientIp = context.Request.UserHostAddress;
            if (!string.IsNullOrEmpty(clientIp))
            {
                string existingXff = context.Request.Headers["X-Forwarded-For"];
                backendReq.Headers["X-Forwarded-For"] = string.IsNullOrEmpty(existingXff)
                    ? clientIp
                    : existingXff + ", " + clientIp;
            }
            string origHost = context.Request.Headers["Host"];
            if (!string.IsNullOrEmpty(origHost))
            {
                backendReq.Headers["X-Forwarded-Host"] = origHost;
            }
            backendReq.Headers["X-Forwarded-Proto"] =
                (context.Request.IsSecureConnection || backendBase.StartsWith("https://", StringComparison.OrdinalIgnoreCase))
                    ? "https"
                    : "http";

            string method = context.Request.HttpMethod.ToUpperInvariant();
            bool hasBody = context.Request.ContentLength > 0 ||
                           !string.IsNullOrEmpty(context.Request.Headers["Transfer-Encoding"]);
            bool isWriteMethod = method == "POST" || method == "PUT" || method == "PATCH";

            if (hasBody)
            {
                if (context.Request.ContentLength > 0)
                {
                    backendReq.ContentLength = context.Request.ContentLength;
                }
                using (Stream reqStream = backendReq.GetRequestStream())
                {
                    context.Request.InputStream.CopyTo(reqStream);
                }
            }
            else if (isWriteMethod)
            {
                backendReq.ContentLength = 0;
            }

            HttpWebResponse backendResp = null;
            try
            {
                backendResp = (HttpWebResponse)backendReq.GetResponse();
            }
            catch (WebException ex)
            {
                backendResp = ex.Response as HttpWebResponse;
                if (backendResp == null)
                {
                    string detail = ex.Message;
                    if (ex.InnerException != null)
                    {
                        detail += " | Inner: " + ex.InnerException.Message;
                    }
                    WriteGatewayError(context, backendBase, detail);
                    return;
                }
            }

            using (backendResp)
            {
                context.Response.TrySkipIisCustomErrors = true;
                context.Response.StatusCode = (int)backendResp.StatusCode;
                if (!string.IsNullOrEmpty(backendResp.StatusDescription))
                {
                    context.Response.StatusDescription = backendResp.StatusDescription;
                }
                if (!string.IsNullOrEmpty(backendResp.ContentType))
                {
                    context.Response.ContentType = backendResp.ContentType;
                }

                bool isSse = !string.IsNullOrEmpty(backendResp.ContentType) &&
                             backendResp.ContentType.IndexOf("text/event-stream", StringComparison.OrdinalIgnoreCase) >= 0;

                foreach (string key in backendResp.Headers.AllKeys)
                {
                    if (string.IsNullOrEmpty(key) || SkipResponseHeaders.Contains(key))
                    {
                        continue;
                    }
                    // Do not emit HSTS over plain-HTTP port 80 IIS sites, otherwise browsers
                    // will force HTTPS on port 443 even when only HTTP port 80 is bound.
                    if (!context.Request.IsSecureConnection &&
                        string.Equals(key, "Strict-Transport-Security", StringComparison.OrdinalIgnoreCase))
                    {
                        continue;
                    }
                    string[] values = backendResp.Headers.GetValues(key);
                    if (values == null)
                    {
                        continue;
                    }
                    foreach (string val in values)
                    {
                        context.Response.AppendHeader(key, val);
                    }
                }

                int code = (int)backendResp.StatusCode;
                if (method != "HEAD" && code != 204 && code != 304)
                {
                    using (Stream respStream = backendResp.GetResponseStream())
                    {
                        if (respStream != null)
                        {
                            if (isSse)
                            {
                                context.Response.BufferOutput = false;
                                context.Response.CacheControl = "no-cache";
                                byte[] buffer = new byte[4096];
                                int read;
                                while ((read = respStream.Read(buffer, 0, buffer.Length)) > 0)
                                {
                                    if (!context.Response.IsClientConnected)
                                    {
                                        break;
                                    }
                                    context.Response.OutputStream.Write(buffer, 0, read);
                                    context.Response.Flush();
                                }
                            }
                            else
                            {
                                respStream.CopyTo(context.Response.OutputStream);
                            }
                        }
                    }
                }
            }
        }

        private static void TryApplyRangeHeader(HttpWebRequest req, string rangeHeader)
        {
            try
            {
                string trimmed = rangeHeader.Trim();
                if (!trimmed.StartsWith("bytes=", StringComparison.OrdinalIgnoreCase))
                {
                    return;
                }
                string spec = trimmed.Substring(6).Split(',')[0].Trim();
                int dash = spec.IndexOf('-');
                if (dash < 0)
                {
                    return;
                }
                string startStr = spec.Substring(0, dash).Trim();
                string endStr = spec.Substring(dash + 1).Trim();
                long startVal, endVal;
                if (startStr.Length > 0 && endStr.Length > 0 &&
                    long.TryParse(startStr, NumberStyles.Integer, CultureInfo.InvariantCulture, out startVal) &&
                    long.TryParse(endStr, NumberStyles.Integer, CultureInfo.InvariantCulture, out endVal))
                {
                    req.AddRange(startVal, endVal);
                }
                else if (startStr.Length > 0 &&
                    long.TryParse(startStr, NumberStyles.Integer, CultureInfo.InvariantCulture, out startVal))
                {
                    req.AddRange(startVal);
                }
            }
            catch
            {
                // Ignore malformed Range header
            }
        }

        private static void WriteGatewayError(HttpContext context, string backendBase, string errorDetail)
        {
            context.Response.TrySkipIisCustomErrors = true;
            context.Response.StatusCode = 502;
            context.Response.ContentType = "text/html; charset=utf-8";
            string html = "<!doctype html><html lang='vi'><head><meta charset='utf-8'><title>Hệ thống tra cứu</title></head>" +
                          "<body style='font-family:Segoe UI,Arial,sans-serif;padding:32px;color:#0f172a'>" +
                          "<h2>Không kết nối được tới dịch vụ Hệ thống tra cứu nền (" + HttpUtility.HtmlEncode(backendBase) + ")</h2>" +
                          "<p>Vui lòng chạy <b>Chay_He_Thong.bat</b> hoặc <b>Cai_Dat_Chay_Nen_Windows.bat</b> (Run as administrator) trên máy chủ.</p>" +
                          "<p style='color:#64748b;font-size:13px'>" + HttpUtility.HtmlEncode(errorDetail ?? string.Empty) + "</p>" +
                          "</body></html>";
            byte[] bytes = Encoding.UTF8.GetBytes(html);
            context.Response.OutputStream.Write(bytes, 0, bytes.Length);
        }
    }
}
