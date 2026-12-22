// Host-only DirectShow diagnostic. Never writes or decodes media samples.
#include <windows.h>
#include <dshow.h>
#include <dvdmedia.h>
#include <vfwmsgs.h>
#include <cstdio>
#include <cstring>

// Sample Grabber is a legacy system filter; these interfaces are not present
// in every Windows SDK. Failure to instantiate it is reported, not bypassed.
static const GUID CLSID_Grab = {0xc1f400a0,0x3f08,0x11d3,{0x9f,0x0b,0x00,0x60,0x08,0x03,0x9e,0x37}};
static const GUID CLSID_Null = {0xc1f400a4,0x3f08,0x11d3,{0x9f,0x0b,0x00,0x60,0x08,0x03,0x9e,0x37}};
static const GUID IID_Grab = {0x6b652fff,0x11fe,0x4fce,{0x92,0xad,0x02,0x66,0xb5,0xd7,0xc7,0x8f}};
static const GUID IID_GrabCB = {0x0579154a,0x2b53,0x4994,{0xb0,0xd0,0xe7,0x73,0x14,0x8e,0xff,0x85}};
struct GrabCB : IUnknown {
    virtual HRESULT STDMETHODCALLTYPE SampleCB(double, IMediaSample*) = 0;
    virtual HRESULT STDMETHODCALLTYPE BufferCB(double, BYTE*, long) = 0;
};
struct Grab : IUnknown {
    virtual HRESULT STDMETHODCALLTYPE SetOneShot(BOOL) = 0;
    virtual HRESULT STDMETHODCALLTYPE SetMediaType(const AM_MEDIA_TYPE*) = 0;
    virtual HRESULT STDMETHODCALLTYPE GetConnectedMediaType(AM_MEDIA_TYPE*) = 0;
    virtual HRESULT STDMETHODCALLTYPE SetBufferSamples(BOOL) = 0;
    virtual HRESULT STDMETHODCALLTYPE GetCurrentBuffer(long*, long*) = 0;
    virtual HRESULT STDMETHODCALLTYPE GetCurrentSample(IMediaSample**) = 0;
    virtual HRESULT STDMETHODCALLTYPE SetCallback(GrabCB*, long) = 0;
};
static void mark(const char* s) {
    std::printf("tick_ms=%llu %s\n", (unsigned long long)GetTickCount64(), s);
    std::fflush(stdout);
}
static void result(const char* s, HRESULT h) {
    std::printf("tick_ms=%llu %s hr=0x%08lx\n",
                (unsigned long long)GetTickCount64(), s, (unsigned long)h);
    std::fflush(stdout);
}
class Callback final : public GrabCB {
    LONG refs = 1, seen = 0;
public:
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID id, void** out) override {
        if (!out) return E_POINTER;
        *out = nullptr;
        if (id == IID_IUnknown || id == IID_GrabCB) {
            *out = static_cast<GrabCB*>(this); AddRef(); return S_OK;
        }
        return E_NOINTERFACE;
    }
    ULONG STDMETHODCALLTYPE AddRef() override { return InterlockedIncrement(&refs); }
    ULONG STDMETHODCALLTYPE Release() override {
        ULONG n = InterlockedDecrement(&refs); if (!n) delete this; return n;
    }
    HRESULT STDMETHODCALLTYPE SampleCB(double, IMediaSample*) override {
        if (InterlockedExchange(&seen, 1) == 0) mark("first_sample callback_enter");
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE BufferCB(double, BYTE*, long) override { return S_OK; }
};
static void free_type(AM_MEDIA_TYPE& t) {
    if (t.cbFormat) CoTaskMemFree(t.pbFormat);
    if (t.pUnk) t.pUnk->Release();
    ZeroMemory(&t, sizeof(t));
}
static void delete_type(AM_MEDIA_TYPE* t) {
    if (t) { free_type(*t); CoTaskMemFree(t); }
}
static bool matching(const AM_MEDIA_TYPE* t) {
    if (!t || t->majortype != MEDIATYPE_Video) return false;
    GUID h264 = {0x34363248,0x0000,0x0010,{0x80,0x00,0x00,0xaa,0x00,0x38,0x9b,0x71}};
    if (t->subtype != h264 || !t->pbFormat) return false;
    const BITMAPINFOHEADER* b = nullptr; REFERENCE_TIME frame = 0;
    if (t->formattype == FORMAT_VideoInfo && t->cbFormat >= sizeof(VIDEOINFOHEADER)) {
        auto* v = reinterpret_cast<const VIDEOINFOHEADER*>(t->pbFormat);
        b = &v->bmiHeader; frame = v->AvgTimePerFrame;
    } else if (t->formattype == FORMAT_VideoInfo2 && t->cbFormat >= sizeof(VIDEOINFOHEADER2)) {
        auto* v = reinterpret_cast<const VIDEOINFOHEADER2*>(t->pbFormat);
        b = &v->bmiHeader; frame = v->AvgTimePerFrame;
    }
    // 30 fps represented in 100 ns units; allow integer rounding only.
    return b && b->biWidth == 1280 && (b->biHeight == 720 || b->biHeight == -720)
        && (frame == 333333 || frame == 333334);
}
// Filter pin IDs are implementation-defined; fail closed if there is not
// exactly one pin in the requested direction.
static HRESULT unique_pin(IBaseFilter* filter, PIN_DIRECTION direction, IPin** out) {
    *out = nullptr;
    IEnumPins* pins = nullptr;
    HRESULT hr = filter->EnumPins(&pins);
    if (hr != S_OK) return FAILED(hr) ? hr : E_UNEXPECTED;
    IPin* selected = nullptr;
    for (;;) {
        IPin* pin = nullptr;
        hr = pins->Next(1, &pin, nullptr);
        if (hr == S_FALSE) {
            hr = selected ? S_OK : VFW_E_NOT_FOUND;
            break;
        }
        if (hr != S_OK) {
            if (SUCCEEDED(hr)) hr = E_UNEXPECTED;
            break;
        }
        PIN_DIRECTION actual;
        hr = pin->QueryDirection(&actual);
        if (hr != S_OK) {
            pin->Release();
            if (SUCCEEDED(hr)) hr = E_UNEXPECTED;
            break;
        }
        if (actual != direction) {
            pin->Release();
            continue;
        }
        if (selected) {
            pin->Release();
            hr = HRESULT_FROM_WIN32(ERROR_DUP_NAME);
            break;
        }
        selected = pin;
    }
    pins->Release();
    if (hr == S_OK) *out = selected;
    else if (selected) selected->Release();
    return hr;
}

static int check_filters() {
    HRESULT hr = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    if (FAILED(hr)) { result("CoInitializeEx", hr); return 1; }
    IBaseFilter *grab = nullptr, *sink = nullptr;
    IPin *input = nullptr, *output = nullptr, *sink_input = nullptr;
    int rc = 1;
#define CHECK(label, expr) do { hr = (expr); result(label, hr); if (hr != S_OK) goto done; } while (0)
    CHECK("CreateSampleGrabber", CoCreateInstance(CLSID_Grab, nullptr, CLSCTX_INPROC_SERVER, IID_IBaseFilter, (void**)&grab));
    CHECK("CreateNullRenderer", CoCreateInstance(CLSID_Null, nullptr, CLSCTX_INPROC_SERVER, IID_IBaseFilter, (void**)&sink));
    CHECK("FindGrabIn", unique_pin(grab, PINDIR_INPUT, &input));
    CHECK("FindGrabOut", unique_pin(grab, PINDIR_OUTPUT, &output));
    CHECK("FindNullIn", unique_pin(sink, PINDIR_INPUT, &sink_input));
    {
        IPin* missing = nullptr;
        hr = unique_pin(sink, PINDIR_OUTPUT, &missing);
        result("FindNullOut (expected not found)", hr);
        if (missing) missing->Release();
        if (hr == VFW_E_NOT_FOUND && !missing) rc = 0;
    }
done:
#undef CHECK
    if (sink_input) sink_input->Release();
    if (output) output->Release();
    if (input) input->Release();
    if (sink) sink->Release();
    if (grab) grab->Release();
    CoUninitialize();
    return rc;
}

int main(int argc, char** argv) {
    if (argc == 2 && std::strcmp(argv[1], "--check-filters") == 0) return check_filters();
    if (argc != 2 || std::strcmp(argv[1], "--run") != 0) {
        std::puts("Usage: dshow_stage_probe.exe --run | --check-filters\n"
                  "--check-filters creates only local software filters; no capture devices.\n"
                  "Explicit --run accesses a video capture device; requires separate authorization.");
        return argc == 2 && std::strcmp(argv[1], "--help") == 0 ? 0 : 2;
    }
    HRESULT hr; int rc = 1;
    IGraphBuilder* graph = nullptr; ICreateDevEnum* dev = nullptr;
    IEnumMoniker* monikers = nullptr; IMoniker* moniker = nullptr;
    IBaseFilter *source = nullptr, *grabfilter = nullptr, *nullfilter = nullptr;
    IEnumPins* pins = nullptr; IPin *capture = nullptr, *gin = nullptr, *gout = nullptr, *nin = nullptr;
    Grab* grab = nullptr; IMediaControl* control = nullptr;
    Callback* callback = nullptr;
    bool com = false;
#define CALL(label, expr) do { mark("before " label); hr = (expr); result("after " label, hr); if (FAILED(hr)) goto done; } while (0)
    CALL("CoInitializeEx", CoInitializeEx(nullptr, COINIT_MULTITHREADED)); com = true;
    CALL("CreateGraph", CoCreateInstance(CLSID_FilterGraph, nullptr, CLSCTX_INPROC_SERVER, IID_IGraphBuilder, (void**)&graph));
    CALL("CreateDeviceEnumerator", CoCreateInstance(CLSID_SystemDeviceEnum, nullptr, CLSCTX_INPROC_SERVER, IID_ICreateDevEnum, (void**)&dev));
    CALL("CreateClassEnumerator", dev->CreateClassEnumerator(CLSID_VideoInputDeviceCategory, &monikers, 0));
    if (!monikers) { mark("no video device enumerator"); goto done; }
    for (;;) {
        mark("before Moniker.Next"); hr = monikers->Next(1, &moniker, nullptr); result("after Moniker.Next", hr);
        if (hr != S_OK) break;
        IPropertyBag* bag = nullptr; VARIANT name; VariantInit(&name);
        mark("before BindToStorage"); hr = moniker->BindToStorage(nullptr, nullptr, IID_IPropertyBag, (void**)&bag); result("after BindToStorage", hr);
        if (SUCCEEDED(hr)) {
            mark("before FriendlyName.Read"); hr = bag->Read(L"FriendlyName", &name, nullptr); result("after FriendlyName.Read", hr);
            bool match = SUCCEEDED(hr) && name.vt == VT_BSTR &&
                wcscmp(name.bstrVal, L"Amba Video Class MJPG+H264") == 0;
            VariantClear(&name); bag->Release();
            if (match) {
                if (source) { mark("ambiguous duplicate friendly name"); goto done; }
                CALL("BindCaptureFilter", moniker->BindToObject(nullptr, nullptr, IID_IBaseFilter, (void**)&source));
            }
        }
        moniker->Release(); moniker = nullptr;
    }
    if (hr != S_FALSE || !source) { mark("exact unique friendly name not found or enumeration failed"); goto done; }
    CALL("AddCaptureFilter", graph->AddFilter(source, L"capture"));
    CALL("EnumCapturePins", source->EnumPins(&pins));
    for (;;) {
        IPin* pin = nullptr; PIN_DIRECTION dir; IAMStreamConfig* config = nullptr;
        mark("before Pin.Next"); hr = pins->Next(1, &pin, nullptr); result("after Pin.Next", hr);
        if (hr != S_OK) break;
        mark("before QueryDirection"); hr = pin->QueryDirection(&dir); result("after QueryDirection", hr);
        if (SUCCEEDED(hr) && dir == PINDIR_OUTPUT) {
            mark("before QueryStreamConfig"); hr = pin->QueryInterface(IID_IAMStreamConfig, (void**)&config); result("after QueryStreamConfig", hr);
            if (SUCCEEDED(hr)) {
                int count = 0, size = 0;
                mark("before GetNumberOfCapabilities"); hr = config->GetNumberOfCapabilities(&count, &size); result("after GetNumberOfCapabilities", hr);
                if (SUCCEEDED(hr) && size > 0 && size <= 65536 && count >= 0 && count <= 10000) {
                    BYTE* caps = new BYTE[size];
                    for (int i = 0; i < count; ++i) {
                        AM_MEDIA_TYPE* type = nullptr;
                        mark("before GetStreamCaps"); hr = config->GetStreamCaps(i, &type, caps); result("after GetStreamCaps", hr);
                        if (SUCCEEDED(hr) && matching(type)) {
                            mark("before SetFormat"); hr = config->SetFormat(type); result("after SetFormat", hr);
                            if (SUCCEEDED(hr)) { capture = pin; pin = nullptr; }
                        }
                        delete_type(type);
                        if (capture) break;
                    }
                    delete[] caps;
                }
                config->Release();
            }
        }
        if (pin) pin->Release();
        if (capture) break;
    }
    if (!capture) { mark("exact advertised H264 1280x720 30 format not found/set"); goto done; }
    CALL("CreateSampleGrabber", CoCreateInstance(CLSID_Grab, nullptr, CLSCTX_INPROC_SERVER, IID_IBaseFilter, (void**)&grabfilter));
    CALL("QuerySampleGrabber", grabfilter->QueryInterface(IID_Grab, (void**)&grab));
    CALL("AddSampleGrabber", graph->AddFilter(grabfilter, L"sample grabber"));
    callback = new Callback;
    CALL("SetCallback", grab->SetCallback(callback, 0));
    CALL("CreateNullRenderer", CoCreateInstance(CLSID_Null, nullptr, CLSCTX_INPROC_SERVER, IID_IBaseFilter, (void**)&nullfilter));
    CALL("AddNullRenderer", graph->AddFilter(nullfilter, L"null renderer"));
    CALL("FindGrabIn", unique_pin(grabfilter, PINDIR_INPUT, &gin));
    CALL("FindGrabOut", unique_pin(grabfilter, PINDIR_OUTPUT, &gout));
    CALL("FindNullIn", unique_pin(nullfilter, PINDIR_INPUT, &nin));
    CALL("ConnectDirectCaptureGrab", graph->ConnectDirect(capture, gin, nullptr));
    {
        AM_MEDIA_TYPE actual = {};
        mark("before ConnectionMediaType");
        hr = capture->ConnectionMediaType(&actual);
        result("after ConnectionMediaType", hr);
        bool exact = SUCCEEDED(hr) && matching(&actual);
        free_type(actual);
        if (!exact) { mark("connected media type is not exact requested format"); goto done; }
        mark("connected media type exact H264 1280x720 30");
    }
    CALL("ConnectDirectGrabNull", graph->ConnectDirect(gout, nin, nullptr));
    CALL("QueryMediaControl", graph->QueryInterface(IID_IMediaControl, (void**)&control));
    mark("before Run"); hr = control->Run(); result("after Run", hr);
    if (hr == S_FALSE) {
        OAFilterState state = State_Stopped;
        mark("before GetState"); hr = control->GetState(0, &state);
        std::printf("tick_ms=%llu after GetState hr=0x%08lx state=%ld\n",
                    (unsigned long long)GetTickCount64(), (unsigned long)hr, (long)state);
        std::fflush(stdout);
    }
    if (FAILED(hr)) goto done;
    mark("waiting 10s for first sample; external watchdog must bound all stages");
    Sleep(10000);
    mark("wait finished");
    rc = 0;
done:
    mark("before cleanup");
    if (control) { mark("before Stop"); hr = control->Stop(); result("after Stop", hr); control->Release(); }
    if (grab) { mark("before clear callback"); hr = grab->SetCallback(nullptr, 0); result("after clear callback", hr); grab->Release(); }
    if (callback) callback->Release();
    if (nin) nin->Release();
    if (gout) gout->Release();
    if (gin) gin->Release();
    if (capture) capture->Release();
    if (pins) pins->Release();
    if (nullfilter) nullfilter->Release();
    if (grabfilter) grabfilter->Release();
    if (source) source->Release();
    if (moniker) moniker->Release();
    if (monikers) monikers->Release();
    if (dev) dev->Release();
    if (graph) graph->Release();
    if (com) CoUninitialize();
    mark("after cleanup");
    return rc;
}
