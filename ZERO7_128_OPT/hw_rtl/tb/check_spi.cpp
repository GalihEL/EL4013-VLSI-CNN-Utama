// SPI alternative for Verilator without --timing. Clock granularity is 10 ns.
// A 125 ns half-cycle alternates 120 ns and 130 ns (4 MHz average SCLK).
#include "Vzero7_128_top.h"
#include "verilated.h"
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>
#include <string>
using namespace std;
static Vzero7_128_top dut;
static int half_ns;
static unsigned long long now=0;

static void advance(int ns) {
    auto edges=((now+ns)/10)-(now/10);
    now+=ns;
    for(unsigned k=0;k<edges;k++){dut.clk=!dut.clk; dut.eval();}
}
static int transfer(int byte) {
    int got=0;
    for(int bit=7;bit>=0;--bit) {
        dut.rp_gpio10=(byte>>bit)&1;
        advance(half_ns);
        got=2*got+dut.rp_gpio9;
        dut.rp_gpio11=1; advance(half_ns);
        dut.rp_gpio11=0;
    }
    return got;
}
static void begin_packet(int opcode) {
    dut.rp_gpio8=0; advance(183); transfer(opcode);
}
static void end_packet() {
    advance(173); dut.rp_gpio8=1; advance(181);
}
static vector<int> read_words(const string& path,size_t expected) {
    ifstream in(path);
    int value;
    vector<int> words;
    while(in>>hex>>value) words.push_back(value);
    if(words.size()!=expected) throw runtime_error(path);
    return words;
}
int main(int argc,char** argv) {
    Verilated::commandArgs(argc,argv);
    int count=stoi(argv[1]);
    half_ns=stoi(argv[2]);
    auto meta=read_words("vectors/meta.mem",24);
    auto crc=read_words("vectors/crc.mem",48);
    dut.clk=0; dut.btn=0; dut.rp_gpio8=1; dut.rp_gpio11=0; dut.rp_gpio10=0;
    dut.eval();advance(213);dut.btn=1;advance(421);
    begin_packet(0xa0);transfer(0x44);end_packet();
    if(!dut.led_right) throw runtime_error("missing error for truncated packet");
    begin_packet(0xf0);end_packet();
    if(dut.led_left || dut.led_right) throw runtime_error("abort failed");
    for(int c=0;c<count;c++) {
        auto src=read_words("vectors/in"+to_string(c)+".mem",16384);
        auto expected=read_words("vectors/out"+to_string(c)+".mem",16384);
        for(int j=0;j<8;j++){
            begin_packet(j ? 0xb0 : 0xa0+(meta[c]>>5));
            for(int k=0;k<2048;k++) transfer(src[j*2048+k]);
            end_packet();
            if(dut.led_right) throw runtime_error("SPI write");
        }
        int wait=0;
        while(!dut.rp_gpio22 && ++wait<500000) advance(20);
        if(!dut.rp_gpio22) throw runtime_error("timeout");
        for(int j=0;j<8;j++){
            begin_packet(0xc0);
            for(int k=0;k<2048;k++){
                int got=transfer(0);
                if(got!=expected[j*2048+k]) throw runtime_error("SPI data mismatch at "+to_string(j*2048+k));
            }
            end_packet();
            if(dut.led_right) throw runtime_error("SPI read");
        }
        if(dut.rp_gpio22 || dut.led_left) throw runtime_error("not idle");
        begin_packet(0xd0);
        if(transfer(0)!=0xa4+(meta[c]>>5)) throw runtime_error("wrong completion marker");
        for(int j=0;j<2;j++) {
            int hi=transfer(0);
            int lo=transfer(0);
            if(hi*256+lo!=crc[2*c+j]) throw runtime_error("CRC mismatch");
        }
        end_packet();
        if(dut.led_right) throw runtime_error("status fault");
        begin_packet(0xf0);end_packet();
        begin_packet(0xd0);
        if(transfer(0)!=0) throw runtime_error("stale completion marker");
        for(int k=0;k<4;k++) transfer(0);
        end_packet();
        cout<<"PASS case="<<c<<" spi_half_ns="<<half_ns<<" exact=16384 chunks=8+8 abort=ok status_crc=ok"<<endl;
    }
    dut.final();
    return 0;
}
