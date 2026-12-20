// Portable Verilator test for systems without --timing support (Colab included).
#include "Vprobe.h"
#include "verilated.h"
#include <iostream>
#include <fstream>
#include <stdexcept>
#include <string>
#include <vector>
using namespace std;
static Vprobe top;
static unsigned long cycles=0;
static void tick() {
    top.clk=1; top.eval(); top.clk=0; top.eval();
    if (++cycles>12000000) throw runtime_error("timeout");
}
static vector<int> read_words(const string& path,int n) {
    ifstream in(path);
    vector<int> words;
    int value;
    while (in>>hex>>value) words.push_back(value);
    if ((int)words.size()!=n) throw runtime_error(path);
    return words;
}
int main(int argc,char** argv) {
    Verilated::commandArgs(argc,argv);
    const vector<int> meta=read_words("vectors/meta.mem",24);
    const vector<int> scores=read_words("vectors/stats.mem",24*5);
    top.clk=0; top.rst_n=0; top.cmd_valid=0; top.s_valid=0; top.m_ready=0;
    for(int k=0;k<6;k++) tick();
    top.rst_n=1; tick();
    top.cmd_valid=1; top.cmd_mode=0; tick(); top.cmd_valid=0;
    top.s_valid=1; top.s_last=1; tick(); top.s_valid=0;
    if(!top.error || !top.cmd_ready) throw runtime_error("expected early last error");
    for(int c=0;c<24;c++) {
        auto src=read_words("vectors/in"+to_string(c)+".mem",16384);
        auto gold=read_words("vectors/out"+to_string(c)+".mem",16384);
        if(!top.cmd_ready) throw runtime_error("missing command ready");
        top.cmd_valid=1; top.cmd_mode=meta[c]>>5; tick();
        top.cmd_valid=0; top.cmd_mode=!top.cmd_mode;
        for(int i=0;i<16384;i++) {
            if(i%137==0) {top.s_valid=0;tick();}
            if(!top.s_ready) throw runtime_error("unexpected input stall");
            top.s_valid=1;top.s_data=src[i];top.s_last=(i==16383);tick();
        }
        auto start=cycles;
        top.s_valid=0;top.s_last=0;
        unsigned issues=0,results=0;
        auto first=cycles,last=cycles;
        while(!top.m_valid) {
            if(top.issue && issues++==0) first=cycles;
            if(top.finish) {results++; last=cycles;}
            tick();
        }
        if(issues!=163840 || results!=issues) throw runtime_error("wrong number of MAC operations");
        auto latency=cycles-start;
        const unsigned measured[]={top.sum,top.cost0,top.cost1,top.cost2,top.cost3};
        for(int i=0;i<5;i++) {
            if(measured[i]!=unsigned(scores[5*c+i])) {
                cerr<<"case "<<c<<" statistic "<<i<<" got "<<measured[i]
                    <<" expected "<<scores[5*c+i]<<endl;
                return 1;
            }
        }
        if((top.noise_bin*4+top.direction)!=(meta[c]&31)) {
            cerr<<"case "<<c<<" bin "<<int(top.noise_bin)<<" dir "<<int(top.direction)
                <<" expected "<<((meta[c]>>2)&7)<<" and "<<(meta[c]&3)<<endl;
            return 1;
        }
        for(int i=0;i<16384;i++) {
            while(!top.m_valid) tick();
            int stalls=i%79==0?3:0;
            for(int k=0;k<=stalls;k++) {
                if(!top.m_valid || top.m_data!=gold[i] || top.m_last!=(i==16383)) {
                    cerr<<"case "<<c<<" pixel "<<i<<" got "<<int(top.m_data)<<" wanted "<<gold[i]<<endl;
                    return 1;
                }
                top.m_ready=k==stalls;tick();top.m_ready=0;
            }
        }
        if(!top.cmd_ready || top.error) throw runtime_error("frame completion");
        cout<<"PASS case="<<c<<" mode="<<(meta[c]>>5)<<" bin="<<int(top.noise_bin)
            <<" dir="<<int(top.direction)<<" stats=ok exact=16384 input_last_to_first_valid="<<latency<<" issue_beats="<<issues<<" mac_span="<<(last-first+1)<<endl;
    }
    top.final();
    return 0;
}
