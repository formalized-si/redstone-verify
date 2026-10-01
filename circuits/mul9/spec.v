module mul9(input a0, input a1, input a2, input a3, input a4, input a5, input a6, input a7, input a8, input b0, input b1, input b2, input b3, input b4, input b5, input b6, input b7, input b8, output p0, output p1, output p2, output p3, output p4, output p5, output p6, output p7, output p8, output p9, output p10, output p11, output p12, output p13, output p14, output p15, output p16, output p17);
  assign {p17, p16, p15, p14, p13, p12, p11, p10, p9, p8, p7, p6, p5, p4, p3, p2, p1, p0} = {a8, a7, a6, a5, a4, a3, a2, a1, a0} * {b8, b7, b6, b5, b4, b3, b2, b1, b0};
endmodule
