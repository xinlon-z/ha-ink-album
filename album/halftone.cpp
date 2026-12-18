// Three-ink direct search. stdin = packed RGB, stdout = ink indices.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <numeric>
#include <random>
#include <vector>

struct V {
    double y, r;
    V operator+(V b) const {return {y+b.y,r+b.r};}
    V operator-(V b) const {return {y-b.y,r-b.r};}
    V operator*(double a) const {return {y*a,r*a};}
    double dot(V b) const {return y*b.y+r*b.r;}
};
constexpr int W=400, R=7, S=W+2*R;
constexpr double RED_Y=.32, CHROMA=.56;
constexpr V ink[]={{0,0},{1,0},{RED_Y,CHROMA}};

// Preserve neutral tones; map out-of-gamut hues to tone plus available red.
V project(double r,double g,double b,double strength) {
    auto linear=[](double x){return x<=.04045?x/12.92:std::pow((x+.055)/1.055,2.4);};
    const double Y=.2126*linear(r)+.7152*linear(g)+.0722*linear(b);
    double y=std::pow(Y,.56);
    double excess=std::max(0.,r-.72*g-.28*b);
    double sat=excess/std::max(.01,r);
    // Reduce yellow/brown leakage into the single chromatic ink.
    double warmth=std::clamp((g-b)/std::max(.01,r-b),0.,1.);
    double red=std::clamp((sat-.20)/.52,0.,1.)*excess*strength*
               (1-.85*std::clamp((warmth-.18)/.48,0.,1.));
    red=std::clamp(red,0.,1.);
    y=std::clamp(y-red*(std::pow(.2126,.56)-RED_Y),0.,1.);
    red=std::min({red,y/RED_Y,(1-y)/(1-RED_Y)});
    return {y,red*CHROMA};
}

int main(int argc,char**argv) {
    if(argc!=4)return 2;
    int H=std::atoi(argv[1]),passes=std::atoi(argv[2]);
    double strength=std::atof(argv[3]);
    if(H<1||H>300||passes<0||passes>30||!std::isfinite(strength))return 2;
    int size=(H+2*R)*S;
    std::vector<V> target(size),grad(size),res(size);
    std::vector<unsigned char> out(size);
    std::vector<int> order;
    for(int y=0;y<H;y++)for(int x=0;x<W;x++){
        unsigned char rgb[3]; if(fread(rgb,1,3,stdin)!=3)return 3;
        int i=(y+R)*S+x+R;
        target[i]=project(rgb[0]/255.,rgb[1]/255.,rgb[2]/255.,strength);
        order.push_back(i);
    }
    // Autocorrelation of Gaussian observer filters. Larger footprint for chroma.
    struct Tap {int offset; V gain;};
    std::vector<Tap> taps;
    auto k=[](int d2){
        auto g=[&](double sigma){return std::exp(-d2/(4*sigma*sigma))/(sigma*sigma);};
        return V{.52*g(.68)+.48*g(1.38),g(1.15)};
    };
    for(int dy=-R;dy<=R;dy++)for(int dx=-R;dx<=R;dx++)
        taps.push_back({dy*S+dx,k(dx*dx+dy*dy)});
    auto mul=[](V a,V b){return V{a.y*b.y,a.r*b.r};};
    auto adjust=[&](int i,V delta){
        for(auto t:taps)grad[i+t.offset]=grad[i+t.offset]+mul(delta,t.gain);
    };
    // Serpentine error diffusion gives a good starting ink distribution.
    for(int y=0;y<H;y++)for(int j=0;j<W;j++){
        int dir=y%2?-1:1,x=dir==1?j:W-1-j,i=(y+R)*S+R+x;
        V a=target[i]+res[i];
        double best=1e9;
        for(int c=0;c<3;c++){
            V e=a-ink[c];if(e.dot(e)<best){out[i]=c;best=e.dot(e);}
        }
        V e=(a-ink[out[i]])*(1./16);
        for(auto [off,v]:std::array<std::pair<int,int>,4>{{{dir,7},{S-dir,3},{S,5},{S+dir,1}}})
            res[i+off]=res[i+off]+e*v;
        adjust(i,ink[out[i]]-target[i]);
    }
    std::mt19937 rng(42);
    auto loss=[&](){
        double total=0;
        for(int i:order)total+=(ink[out[i]]-target[i]).dot(grad[i]);
        return total/(W*H);
    };
    const double initial=loss();
    for(int p=0;p<passes;p++){
        int changes=0;
        std::shuffle(order.begin(),order.end(),rng);
        for(int i:order){
            double best=-1e-10;int swap=-1,candidate=out[i];
            for(int c=0;c<3;c++){
                V d=ink[c]-ink[out[i]];
                double delta=d.dot(grad[i]*2+mul(k(0),d));
                if(delta<best){best=delta;candidate=c;}
            }
            for(int dy=-1;dy<=1;dy++)for(int dx=-1;dx<=1;dx++){
                int j=i+dy*S+dx;
                if(j/S<R||j/S>=H+R||j%S<R||j%S>=W+R||out[j]==out[i])continue;
                V d=ink[out[j]]-ink[out[i]];
                double delta=2*d.dot(grad[i]-grad[j]+mul(k(0)-k(dx*dx+dy*dy),d));
                if(delta<best){best=delta;candidate=out[j];swap=j;}
            }
            if(candidate!=out[i]){
                V d=ink[candidate]-ink[out[i]];
                adjust(i,d);
                if(swap>=0){adjust(swap,d*(-1));out[swap]=out[i];}
                out[i]=candidate;changes++;
            }
        }
        if(!changes)break;
    }
    fprintf(stderr,"observer loss %.9f -> %.9f\n",initial,loss());
    for(int y=0;y<H;y++)if(fwrite(&out[(y+R)*S+R],1,W,stdout)!=W)return 4;
}
