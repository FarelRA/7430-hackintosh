// Capture one frame from the default video device and report luma statistics.
// usage: camera_probe [seconds]
#import <Foundation/Foundation.h>
#import <AVFoundation/AVFoundation.h>
#import <CoreVideo/CoreVideo.h>

@interface Cam : NSObject <AVCaptureVideoDataOutputSampleBufferDelegate>
@property (nonatomic, strong) AVCaptureSession *session;
@property (nonatomic, assign) BOOL done;
@property (nonatomic, assign) double mean;
@property (nonatomic, assign) double var;
@property (nonatomic, assign) int w, h;
@end

@implementation Cam
- (void)captureOutput:(AVCaptureOutput *)output
 didOutputSampleBuffer:(CMSampleBufferRef)sbuf
        fromConnection:(AVCaptureConnection *)conn {
    if (self.done) return;
    CVPixelBufferRef pb = CMSampleBufferGetImageBuffer(sbuf);
    if (!pb) return;
    CVPixelBufferLockBaseAddress(pb, kCVPixelBufferLock_ReadOnly);
    size_t w = CVPixelBufferGetWidth(pb), h = CVPixelBufferGetHeight(pb);
    size_t stride = CVPixelBufferGetBytesPerRow(pb);
    uint8_t *base = CVPixelBufferGetBaseAddress(pb);
    OSType fmt = CVPixelBufferGetPixelFormatType(pb);
    double sum = 0, sum2 = 0;
    size_t n = 0;
    if (fmt == kCVPixelFormatType_32BGRA) {
        for (size_t y = 0; y < h; y += 4) {
            uint8_t *row = base + y * stride;
            for (size_t x = 0; x < w; x += 4) {
                double l = 0.114 * row[x*4+0] + 0.587 * row[x*4+1] + 0.299 * row[x*4+2];
                sum += l; sum2 += l * l; n++;
            }
        }
    } else if (fmt == kCVPixelFormatType_420YpCbCr8BiPlanarFullRange ||
               fmt == kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange) {
        uint8_t *ybase = CVPixelBufferGetBaseAddressOfPlane(pb, 0);
        size_t ystride = CVPixelBufferGetBytesPerRowOfPlane(pb, 0);
        for (size_t yy = 0; yy < h; yy += 4) {
            uint8_t *row = ybase + yy * ystride;
            for (size_t x = 0; x < w; x += 4) {
                double l = row[x]; sum += l; sum2 += l * l; n++;
            }
        }
    }
    CVPixelBufferUnlockBaseAddress(pb, kCVPixelBufferLock_ReadOnly);
    if (n) {
        self.mean = sum / n;
        self.var = sum2 / n - self.mean * self.mean;
        self.w = (int)w; self.h = (int)h;
        self.done = YES;
    }
}
@end

int main(int argc, char **argv) {
    @autoreleasepool {
        double seconds = argc > 1 ? atof(argv[1]) : 6.0;

        AVAuthorizationStatus auth = [AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeVideo];
        if (auth == AVAuthorizationStatusDenied || auth == AVAuthorizationStatusRestricted) {
            fprintf(stderr, "camera access denied\n");
            return 2;
        }
        if (auth == AVAuthorizationStatusNotDetermined) {
            __block BOOL done = NO, granted = NO;
            [AVCaptureDevice requestAccessForMediaType:AVMediaTypeVideo
                                     completionHandler:^(BOOL ok) { granted = ok; done = YES; }];
            NSDate *end = [NSDate dateWithTimeIntervalSinceNow:10];
            while (!done && [end timeIntervalSinceNow] > 0)
                [[NSRunLoop currentRunLoop] runMode:NSDefaultRunLoopMode
                                         beforeDate:[NSDate dateWithTimeIntervalSinceNow:0.1]];
            if (!granted) { fprintf(stderr, "camera access not granted\n"); return 2; }
        }

        AVCaptureDevice *dev = [AVCaptureDevice defaultDeviceWithMediaType:AVMediaTypeVideo];
        if (!dev) { fprintf(stderr, "no video device\n"); return 1; }

        Cam *cam = [Cam new];
        cam.session = [AVCaptureSession new];
        [cam.session beginConfiguration];
        cam.session.sessionPreset = AVCaptureSessionPreset1280x720;
        NSError *err = nil;
        AVCaptureDeviceInput *input = [AVCaptureDeviceInput deviceInputWithDevice:dev error:&err];
        if (!input) { fprintf(stderr, "input: %s\n", err.localizedDescription.UTF8String); return 1; }
        if ([cam.session canAddInput:input]) [cam.session addInput:input];
        AVCaptureVideoDataOutput *out = [AVCaptureVideoDataOutput new];
        out.videoSettings = @{ (id)kCVPixelBufferPixelFormatTypeKey: @(kCVPixelFormatType_32BGRA) };
        [out setSampleBufferDelegate:cam queue:dispatch_queue_create("cam", NULL)];
        if ([cam.session canAddOutput:out]) [cam.session addOutput:out];
        [cam.session commitConfiguration];
        [cam.session startRunning];

        NSDate *end = [NSDate dateWithTimeIntervalSinceNow:seconds];
        while (!cam.done && [end timeIntervalSinceNow] > 0)
            [[NSRunLoop currentRunLoop] runMode:NSDefaultRunLoopMode
                                     beforeDate:[NSDate dateWithTimeIntervalSinceNow:0.1]];
        [cam.session stopRunning];

        if (!cam.done) { fprintf(stderr, "no frame received\n"); return 1; }
        printf("camera %dx%d mean=%.2f variance=%.2f\n", cam.w, cam.h, cam.mean, cam.var);
    }
    return 0;
}
